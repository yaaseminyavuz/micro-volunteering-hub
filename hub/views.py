import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView, redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError, OperationalError, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .decorators import role_required
from .forms import AccountDeleteForm, ProfileForm, RegisterForm, ReviewForm, SubmissionForm, TaskForm
from .models import (
    Category,
    ImpactMetric,
    MicroTask,
    SkillTag,
    TaskCompletion,
    TaskSkill,
    User,
    UserBadge,
)

logger = logging.getLogger("hub")

Role = User.Role
CStatus = TaskCompletion.Status


def redirect_next(request, default, **kwargs):
    """POST ile gelen 'next' değeri güvenliyse oraya, değilse varsayılan adrese yönlendirir."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(default, **kwargs)


# --------------------------------------------------------------------------
# Genel sayfalar
# --------------------------------------------------------------------------
def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


def home(request):
    totals = ImpactMetric.objects.aggregate(minutes=Sum("minutes_contributed"))
    stats = {
        "volunteers": User.objects.filter(role=Role.VOLUNTEER, is_active=True).count(),
        "organizations": User.objects.filter(role=Role.ORGANIZATION, is_active=True).count(),
        "open_tasks": services.available_tasks().count(),
        "approved": TaskCompletion.objects.filter(status=CStatus.APPROVED).count(),
        "minutes": totals["minutes"] or 0,
    }
    latest = list(services.available_tasks(request.user).order_by("-created_at")[:3])
    categories = Category.objects.all()
    return render(request, "home.html", {"stats": stats, "latest_tasks": latest, "categories": categories})


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
        login(request, user)
        messages.success(request, "Hoş geldin! Hesabın oluşturuldu.")
        if user.is_volunteer:
            messages.info(request, "Sana uygun görevleri önerebilmemiz için profilinden yeteneklerini seç.")
            return redirect("profile")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


class ChangePasswordView(PasswordChangeView):
    template_name = "registration/password_change_form.html"
    success_url = reverse_lazy("profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Parolan güncellendi.")
        return response


def privacy(request):
    return render(request, "privacy.html")


@login_required
def account_delete(request):
    user = request.user
    if user.is_platform_admin:
        raise PermissionDenied
    form = AccountDeleteForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # Kurum silinince görevleri de silinir; etkilenen gönüllülerin istatistikleri güncellenir.
            affected = list(
                TaskCompletion.objects.filter(task__organization=user, status=CStatus.APPROVED)
                .values_list("volunteer_id", flat=True)
            )
            user_pk = user.pk
            user.delete()
            for volunteer in User.objects.filter(pk__in=affected):
                services.recalculate_impact(volunteer)
        logout(request)
        logger.info("Hesap silindi: id=%s", user_pk)
        messages.success(request, "Hesabın ve verilerin silindi.")
        return redirect("home")
    return render(request, "account_delete.html", {"form": form})


# --------------------------------------------------------------------------
# Profil ve panel
# --------------------------------------------------------------------------
@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, "Profilin güncellendi.")
        return redirect("profile")
    return render(request, "profile.html", {"form": form})


@login_required
def dashboard(request):
    user = request.user
    if user.is_volunteer:
        impact = services.get_impact(user)
        earned = UserBadge.objects.filter(user=user).select_related("badge")
        context = {
            "impact": impact,
            "earned": earned,
            "recommended": services.recommended_tasks(user),
            "has_skills": user.user_skills.exists(),
            "recent": TaskCompletion.objects.filter(volunteer=user).select_related("task", "task__organization")[:5],
            "pending_count": TaskCompletion.objects.filter(volunteer=user, status=CStatus.SUBMITTED).count(),
            "next_badges": [r for r in services.badge_progress(user) if not r["earned"]][:2],
        }
        return render(request, "dashboard_volunteer.html", context)

    if user.is_organization:
        tasks = (
            MicroTask.objects.filter(organization=user)
            .annotate(
                pending=Count("completions", filter=Q(completions__status=CStatus.SUBMITTED), distinct=True),
                approved=Count("completions", filter=Q(completions__status=CStatus.APPROVED), distinct=True),
                total=Count("completions", distinct=True),
            )
            .order_by("-created_at")
        )
        task_list = list(tasks)
        context = {
            "tasks": task_list,
            "pending_total": sum(t.pending for t in task_list),
            "approved_total": sum(t.approved for t in task_list),
            "open_count": sum(1 for t in task_list if t.status == MicroTask.Status.OPEN),
        }
        return render(request, "dashboard_organization.html", context)

    # Yönetici
    context = {
        "counts": {
            "volunteers": User.objects.filter(role=Role.VOLUNTEER).count(),
            "organizations": User.objects.filter(role=Role.ORGANIZATION).count(),
            "tasks": MicroTask.objects.count(),
            "open_tasks": MicroTask.objects.filter(status=MicroTask.Status.OPEN).count(),
            "submissions": TaskCompletion.objects.count(),
            "approved": TaskCompletion.objects.filter(status=CStatus.APPROVED).count(),
            "pending": TaskCompletion.objects.filter(status=CStatus.SUBMITTED).count(),
        },
        "recent_tasks": MicroTask.objects.select_related("organization", "category")[:6],
        "recent_users": User.objects.order_by("-date_joined")[:6],
    }
    return render(request, "dashboard_admin.html", context)


# --------------------------------------------------------------------------
# Görevler
# --------------------------------------------------------------------------
def task_list(request):
    tasks = services.available_tasks(request.user)

    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    skill = request.GET.get("skill", "").strip()
    max_minutes = request.GET.get("max_minutes", "").strip()
    sort = request.GET.get("sort", "")

    if q:
        tasks = tasks.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if category.isdigit():
        tasks = tasks.filter(category_id=int(category))
    if skill.isdigit():
        tasks = tasks.filter(pk__in=TaskSkill.objects.filter(skill_id=int(skill)).values('task_id'))
    if max_minutes.isdigit():
        tasks = tasks.filter(estimated_minutes__lte=int(max_minutes))

    can_match = request.user.is_authenticated and request.user.is_volunteer
    if sort == "newest" or not can_match:
        tasks = tasks.order_by("-created_at")
    elif sort == "shortest":
        tasks = tasks.order_by("estimated_minutes", "-created_at")
    else:
        sort = "recommended"
        tasks = tasks.order_by("-match_count", "-created_at")

    params = {k: v for k, v in request.GET.items() if k != "page" and v}
    page = Paginator(tasks, 9).get_page(request.GET.get("page"))
    context = {
        "page": page,
        "categories": Category.objects.all(),
        "skills": SkillTag.objects.all(),
        "q": q,
        "selected_category": category,
        "selected_skill": skill,
        "max_minutes": max_minutes,
        "sort": sort,
        "can_match": can_match,
        "querystring": urlencode(params) + "&" if params else "",
        "minute_options": [5, 10, 15, 30],
    }
    return render(request, "task_list.html", context)


@transaction.atomic
def _save_submission(task_pk, user, text):
    """Görev satırını kilitleyip kontenjanı yeniden kontrol eder (aynı anda gelen istekler aşamaz)."""
    task = MicroTask.objects.select_for_update().get(pk=task_pk)
    completion = TaskCompletion.objects.filter(task=task, volunteer=user).first()
    if not task.accepts_submissions or (completion and completion.status != CStatus.REJECTED):
        return False
    completion = completion or TaskCompletion(task=task, volunteer=user)
    completion.submission_text = text
    completion.status = CStatus.SUBMITTED
    completion.feedback = ""
    completion.submitted_at = timezone.now()
    completion.reviewed_at = None
    completion.save()
    return True


def task_detail(request, pk):
    task = get_object_or_404(services.annotate_tasks(MicroTask.objects.all(), request.user), pk=pk)
    user = request.user
    completion = None
    form = None
    if user.is_authenticated and user.is_volunteer:
        completion = TaskCompletion.objects.filter(task=task, volunteer=user).first()

    # Reddedilmiş katkı kontenjanı tutmaz; yeniden göndermek için de yer olması yeterlidir.
    can_submit = (
        user.is_authenticated
        and user.is_volunteer
        and task.accepts_submissions
        and (completion is None or completion.status == CStatus.REJECTED)
    )

    if request.method == "POST":
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not user.is_volunteer:
            raise PermissionDenied
        if not can_submit:
            messages.error(request, "Bu göreve şu anda katkı gönderemezsin.")
            return redirect("task_detail", pk=task.pk)
        form = SubmissionForm(request.POST)
        if form.is_valid():
            text = form.cleaned_data["submission_text"]
            try:
                saved = _save_submission(task.pk, user, text)
            except IntegrityError:
                logger.warning("Yinelenen katkı engellendi: görev=%s kullanıcı=%s", task.pk, user.pk)
                saved = False
            except DatabaseError:
                logger.exception("Katkı kaydedilemedi, işlem geri alındı: görev=%s", task.pk)
                messages.error(request, "Katkın şu anda kaydedilemedi. Hiçbir değişiklik yapılmadı; lütfen tekrar dene.")
                return redirect("task_detail", pk=task.pk)
            if saved:
                messages.success(request, "Katkın gönderildi. Kurum inceledikten sonra sonucu burada göreceksin.")
            else:
                messages.error(request, "Bu göreve şu anda katkı gönderemezsin.")
            return redirect("task_detail", pk=task.pk)
    elif can_submit:
        initial = {"submission_text": completion.submission_text} if completion else None
        form = SubmissionForm(initial=initial)

    is_owner = user.is_authenticated and task.organization_id == user.pk
    context = {
        "task": task,
        "required_skills": task.required_skills,
        "completion": completion,
        "form": form,
        "can_submit": can_submit,
        "is_owner": is_owner,
        "can_manage": is_owner or (user.is_authenticated and user.is_platform_admin),
        "pending_count": task.completions.filter(status=CStatus.SUBMITTED).count() if is_owner else 0,
        "user_skill_ids": set(user.user_skills.values_list("skill_id", flat=True))
        if user.is_authenticated and user.is_volunteer
        else set(),
    }
    return render(request, "task_detail.html", context)


@role_required(Role.ORGANIZATION)
def task_create(request):
    form = TaskForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            task = form.save(commit=False)
            task.organization = request.user
            task.save()
            form.save_skills(task)
        messages.success(request, "Görev yayınlandı.")
        return redirect("task_detail", pk=task.pk)
    return render(request, "task_form.html", {"form": form, "editing": False})


@role_required(Role.ORGANIZATION)
def task_edit(request, pk):
    task = get_object_or_404(MicroTask, pk=pk, organization=request.user)
    form = TaskForm(request.POST or None, instance=task)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            task = form.save()
            form.save_skills(task)
        messages.success(request, "Görev güncellendi.")
        return redirect("task_detail", pk=task.pk)
    return render(request, "task_form.html", {"form": form, "editing": True, "task": task})


@role_required(Role.ORGANIZATION, Role.ADMIN)
def task_delete(request, pk):
    task = get_object_or_404(MicroTask, pk=pk)
    if request.user.is_organization and task.organization_id != request.user.pk:
        raise PermissionDenied
    if request.method == "POST":
        title = task.title
        with transaction.atomic():
            volunteers = list(task.completions.filter(status=CStatus.APPROVED).values_list("volunteer_id", flat=True))
            task.delete()
            # Silinen görevin onaylı katkıları istatistiklerden de düşer.
            for volunteer in User.objects.filter(pk__in=volunteers):
                services.recalculate_impact(volunteer)
        messages.success(request, f"“{title}” görevi silindi.")
        return redirect("panel_tasks" if request.user.is_platform_admin else "dashboard")
    return render(request, "task_confirm_delete.html", {"task": task})


@role_required(Role.ORGANIZATION, Role.ADMIN)
@require_POST
def task_toggle(request, pk):
    task = get_object_or_404(MicroTask, pk=pk)
    if request.user.is_organization and task.organization_id != request.user.pk:
        raise PermissionDenied
    if task.status == MicroTask.Status.OPEN:
        task.status = MicroTask.Status.CLOSED
        messages.success(request, "Görev kapatıldı.")
    else:
        task.status = MicroTask.Status.OPEN
        messages.success(request, "Görev yeniden açıldı.")
    task.save(update_fields=["status"])
    return redirect_next(request, "task_detail", pk=task.pk)


@role_required(Role.ORGANIZATION)
def task_submissions(request, pk):
    task = get_object_or_404(MicroTask, pk=pk, organization=request.user)
    status = request.GET.get("status", "")
    completions = task.completions.select_related("volunteer")
    if status in dict(CStatus.choices):
        completions = completions.filter(status=status)
    counts = {
        "all": task.completions.count(),
        "submitted": task.completions.filter(status=CStatus.SUBMITTED).count(),
        "approved": task.completions.filter(status=CStatus.APPROVED).count(),
        "rejected": task.completions.filter(status=CStatus.REJECTED).count(),
    }
    return render(
        request,
        "task_submissions.html",
        {"task": task, "completions": completions, "counts": counts, "status": status},
    )


@role_required(Role.ORGANIZATION)
@require_POST
def review_submission(request, pk):
    completion = get_object_or_404(
        TaskCompletion.objects.select_related("task", "volunteer"), pk=pk, task__organization=request.user
    )
    back = redirect("task_submissions", pk=completion.task_id)

    form = ReviewForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return back

    approved = form.cleaned_data["decision"] == "approve"
    try:
        # Karar, istatistik ve rozet tek işlemdir: biri başarısız olursa hepsi geri alınır.
        with transaction.atomic():
            completion = (
                TaskCompletion.objects.select_for_update()
                .select_related("task", "volunteer")
                .get(pk=completion.pk)
            )
            if completion.status != CStatus.SUBMITTED:
                messages.warning(request, "Bu katkı zaten değerlendirilmiş.")
                return back
            completion.status = CStatus.APPROVED if approved else CStatus.REJECTED
            completion.feedback = form.cleaned_data["feedback"]
            completion.reviewed_at = timezone.now()
            completion.save()
            if settings.SIMULATE_DB_FAILURE:
                raise OperationalError("Simüle edilmiş veritabanı hatası (SIMULATE_DB_FAILURE)")
            new_badges = services.recalculate_impact(completion.volunteer)
    except DatabaseError:
        logger.exception("Değerlendirme başarısız, işlem geri alındı: katkı=%s", pk)
        messages.error(request, "Değerlendirme kaydedilemedi. Hiçbir değişiklik yapılmadı; lütfen tekrar dene.")
        return back

    if approved:
        messages.success(request, f"{completion.volunteer.display_name} adlı gönüllünün katkısı onaylandı.")
        if new_badges:
            names = ", ".join(b.name for b in new_badges)
            messages.info(request, f"Gönüllü yeni rozet kazandı: {names}")
    else:
        messages.success(request, "Katkı reddedildi; gönüllü gerekçeni görecek ve yeniden gönderebilecek.")
    return redirect("task_submissions", pk=completion.task_id)


# --------------------------------------------------------------------------
# Gönüllü sayfaları
# --------------------------------------------------------------------------
@role_required(Role.VOLUNTEER)
def my_contributions(request):
    completions = TaskCompletion.objects.filter(volunteer=request.user).select_related(
        "task", "task__organization", "task__category"
    )
    status = request.GET.get("status", "")
    if status in dict(CStatus.choices):
        completions = completions.filter(status=status)
    return render(
        request,
        "my_contributions.html",
        {"completions": completions, "status": status, "impact": services.get_impact(request.user)},
    )


@role_required(Role.VOLUNTEER)
def badges(request):
    return render(
        request,
        "badges.html",
        {"rows": services.badge_progress(request.user), "impact": services.get_impact(request.user)},
    )


# --------------------------------------------------------------------------
# Yönetici paneli
# --------------------------------------------------------------------------
@role_required(Role.ADMIN)
def panel_users(request):
    users = User.objects.all().order_by("-date_joined")
    role = request.GET.get("role", "")
    q = request.GET.get("q", "").strip()
    if role in dict(Role.choices):
        users = users.filter(role=role)
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(email__icontains=q) | Q(organization_name__icontains=q)
            | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        )
    page = Paginator(users, 20).get_page(request.GET.get("page"))
    params = {k: v for k, v in request.GET.items() if k != "page" and v}
    return render(
        request,
        "panel_users.html",
        {"page": page, "role": role, "q": q, "roles": Role.choices,
         "querystring": urlencode(params) + "&" if params else ""},
    )


@role_required(Role.ADMIN)
@require_POST
def panel_user_toggle(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "Kendi hesabını devre dışı bırakamazsın.")
    elif user.is_superuser:
        messages.error(request, "Süper kullanıcı hesapları buradan değiştirilemez.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"{user.username} hesabı {'etkinleştirildi' if user.is_active else 'devre dışı bırakıldı'}.")
    return redirect_next(request, "panel_users")


@role_required(Role.ADMIN)
def panel_tasks(request):
    tasks = MicroTask.objects.select_related("organization", "category").annotate(
        total=Count("completions", distinct=True)
    )
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    if status in dict(MicroTask.Status.choices):
        tasks = tasks.filter(status=status)
    if q:
        tasks = tasks.filter(Q(title__icontains=q) | Q(organization__organization_name__icontains=q))
    page = Paginator(tasks, 20).get_page(request.GET.get("page"))
    params = {k: v for k, v in request.GET.items() if k != "page" and v}
    return render(
        request,
        "panel_tasks.html",
        {"page": page, "status": status, "q": q, "statuses": MicroTask.Status.choices,
         "querystring": urlencode(params) + "&" if params else ""},
    )


# --------------------------------------------------------------------------
# Hata sayfaları
# --------------------------------------------------------------------------
def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    return render(request, "500.html", status=500)
