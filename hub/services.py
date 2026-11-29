"""İş mantığı: kural tabanlı görev eşleştirme, etki istatistikleri ve rozetler."""
from django.db.models import Count, F, IntegerField, Q, Sum, Value
from django.utils import timezone

from .models import (
    Badge,
    ImpactMetric,
    MicroTask,
    TaskCompletion,
    UserBadge,
    UserSkill,
)


# --------------------------------------------------------------------------
# Görev sorguları ve eşleştirme
# --------------------------------------------------------------------------
def annotate_tasks(queryset, user=None):
    """
    Görevlere şu alanları ekler:
      participant_count : reddedilmemiş katılım sayısı
      required_count    : görevin gerektirdiği yetenek sayısı
      match_count       : kullanıcının sahip olduğu gerekli yetenek sayısı (kural tabanlı eşleşme)
    """
    skill_ids = []
    if user is not None and getattr(user, "is_authenticated", False):
        skill_ids = list(UserSkill.objects.filter(user=user).values_list("skill_id", flat=True))

    if skill_ids:
        match_count = Count("task_skills", filter=Q(task_skills__skill_id__in=skill_ids), distinct=True)
    else:
        match_count = Value(0, output_field=IntegerField())

    return queryset.select_related("organization", "category").annotate(
        participant_count=Count(
            "completions",
            filter=Q(completions__status__in=[TaskCompletion.Status.SUBMITTED, TaskCompletion.Status.APPROVED]),
            distinct=True,
        ),
        required_count=Count("task_skills", distinct=True),
        match_count=match_count,
    )


def open_tasks(user=None):
    """Şu an başvuruya açık görevler (kapalı, süresi dolmuş ve kontenjanı dolanlar hariç)."""
    today = timezone.localdate()
    queryset = MicroTask.objects.filter(status=MicroTask.Status.OPEN).filter(
        Q(deadline__isnull=True) | Q(deadline__gte=today)
    )
    return annotate_tasks(queryset, user)


def available_tasks(user=None):
    return open_tasks(user).filter(participant_count__lt=F("max_volunteers"))


def recommended_tasks(user, limit=6):
    """Kullanıcının yetenekleriyle en az bir yeteneği eşleşen açık görevler, en iyi eşleşme önce."""
    if not UserSkill.objects.filter(user=user).exists():
        return []
    taken = TaskCompletion.objects.filter(volunteer=user).values_list("task_id", flat=True)
    queryset = (
        available_tasks(user)
        .exclude(pk__in=list(taken))
        .exclude(organization=user)
        .filter(match_count__gt=0)
        .order_by("-match_count", "-created_at")
    )
    return list(queryset[:limit])


# --------------------------------------------------------------------------
# Etki istatistikleri ve rozetler
# --------------------------------------------------------------------------
def get_impact(user):
    impact, _ = ImpactMetric.objects.get_or_create(user=user)
    return impact


def recalculate_impact(user):
    """
    Onaylanmış katkılardan istatistikleri yeniden hesaplar (tutarlılık için artımlı değil, toplamdan)
    ve hak edilen rozetleri verir. Yeni kazanılan rozetlerin listesini döndürür.
    """
    approved = TaskCompletion.objects.filter(volunteer=user, status=TaskCompletion.Status.APPROVED)
    totals = approved.aggregate(count=Count("id"), minutes=Sum("task__estimated_minutes"))
    impact = get_impact(user)
    impact.tasks_completed = totals["count"] or 0
    impact.minutes_contributed = totals["minutes"] or 0
    impact.save()
    return award_badges(user, impact)


def badge_value(badge, impact):
    if badge.metric == Badge.Metric.TASKS:
        return impact.tasks_completed
    return impact.minutes_contributed


def award_badges(user, impact=None):
    impact = impact or get_impact(user)
    already = set(UserBadge.objects.filter(user=user).values_list("badge_id", flat=True))
    new_badges = []
    for badge in Badge.objects.all():
        if badge.pk not in already and badge_value(badge, impact) >= badge.threshold:
            UserBadge.objects.get_or_create(user=user, badge=badge)
            new_badges.append(badge)
    return new_badges


def badge_progress(user):
    """Tüm rozetler için (rozet, kazanıldı mı, yüzde ilerleme, mevcut değer) listesi."""
    impact = get_impact(user)
    earned = set(UserBadge.objects.filter(user=user).values_list("badge_id", flat=True))
    rows = []
    for badge in Badge.objects.all():
        value = badge_value(badge, impact)
        percent = 100 if badge.pk in earned else min(int(value * 100 / max(badge.threshold, 1)), 100)
        rows.append(
            {
                "badge": badge,
                "earned": badge.pk in earned,
                "percent": percent,
                "value": value,
            }
        )
    return rows
