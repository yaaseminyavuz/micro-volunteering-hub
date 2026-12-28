"""Birim, entegrasyon ve işlevsel testler.  Çalıştırmak için: python manage.py test"""
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import (
    Badge,
    Category,
    ImpactMetric,
    MicroTask,
    SkillTag,
    TaskCompletion,
    TaskSkill,
    User,
    UserBadge,
    UserSkill,
)

PASSWORD = "Str0ng-Pass!word1"


def make_user(username, role=User.Role.VOLUNTEER, **extra):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, role=role, **extra
    )


def make_task(org, title="Örnek görev", minutes=10, skills=(), **extra):
    category = extra.pop("category", None) or Category.objects.first()
    task = MicroTask.objects.create(
        organization=org, title=title, description="Açıklama", estimated_minutes=minutes,
        category=category, **extra
    )
    for skill in skills:
        TaskSkill.objects.create(task=task, skill=skill)
    return task


class BaseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_basics", stdout=StringIO())
        cls.skill_a = SkillTag.objects.get(name="Redaksiyon")
        cls.skill_b = SkillTag.objects.get(name="Araştırma")
        cls.org = make_user("kurum1", User.Role.ORGANIZATION, organization_name="Kurum Bir")
        cls.org2 = make_user("kurum2", User.Role.ORGANIZATION, organization_name="Kurum İki")
        cls.vol = make_user("gonullu1", first_name="Ali", last_name="Veli")
        cls.vol2 = make_user("gonullu2")
        cls.admin = make_user("yonetici", User.Role.ADMIN)


class ModelTests(BaseTestCase):
    def test_superuser_becomes_admin_role_and_staff(self):
        root = User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.assertEqual(root.role, User.Role.ADMIN)
        self.assertTrue(root.is_staff)

    def test_staff_flag_follows_role(self):
        self.assertTrue(self.admin.is_staff)
        self.assertFalse(self.vol.is_staff)
        self.assertFalse(self.org.is_staff)

    def test_display_name(self):
        self.assertEqual(self.org.display_name, "Kurum Bir")
        self.assertEqual(self.vol.display_name, "Ali Veli")
        self.assertEqual(self.vol2.display_name, "gonullu2")

    def test_task_state_helpers(self):
        task = make_task(self.org, max_volunteers=1)
        self.assertTrue(task.accepts_submissions)
        TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="metin")
        self.assertEqual(task.spots_left, 0)
        self.assertFalse(task.accepts_submissions)
        self.assertEqual(task.state_label, "Kontenjan doldu")

    def test_expired_task(self):
        task = make_task(self.org, deadline=timezone.localdate() - timedelta(days=1))
        self.assertTrue(task.is_expired)
        self.assertFalse(task.accepts_submissions)

    def test_unique_completion_per_volunteer(self):
        from django.db import IntegrityError, transaction

        task = make_task(self.org)
        TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="a")
        with self.assertRaises(IntegrityError), transaction.atomic():
            TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="b")


class PublicPageTests(BaseTestCase):
    def test_public_pages_load(self):
        task = make_task(self.org)
        for url in [reverse("home"), reverse("task_list"), reverse("task_detail", args=[task.pk]),
                    reverse("login"), reverse("register"), reverse("healthz")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_unknown_page_is_404(self):
        self.assertEqual(self.client.get("/yok-boyle-bir-sayfa/").status_code, 404)
        self.assertEqual(self.client.get(reverse("task_detail", args=[99999])).status_code, 404)

    def test_protected_pages_redirect_to_login(self):
        for name in ["dashboard", "profile", "task_create", "my_contributions", "badges", "panel_users"]:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])


class RegistrationTests(BaseTestCase):
    def data(self, **overrides):
        data = {
            "username": "yeni", "first_name": "Yeni", "last_name": "Kullanıcı", "email": "yeni@example.com",
            "role": "volunteer", "organization_name": "", "privacy_consent": "on", "password1": PASSWORD, "password2": PASSWORD,
        }
        data.update(overrides)
        return data

    def test_volunteer_registration_logs_in(self):
        response = self.client.post(reverse("register"), self.data())
        self.assertRedirects(response, reverse("profile"))
        user = User.objects.get(username="yeni")
        self.assertEqual(user.role, User.Role.VOLUNTEER)
        self.assertNotEqual(user.password, PASSWORD)  # parola özetlenmiş olmalı
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_organization_registration_requires_name(self):
        response = self.client.post(reverse("register"), self.data(role="organization"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="yeni").exists())
        response = self.client.post(
            reverse("register"), self.data(role="organization", organization_name="Yeni Dernek")
        )
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(User.objects.get(username="yeni").role, User.Role.ORGANIZATION)

    def test_cannot_register_as_admin(self):
        response = self.client.post(reverse("register"), self.data(role="admin"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="yeni").exists())

    def test_duplicate_email_rejected(self):
        self.client.post(reverse("register"), self.data(email="gonullu1@example.com"))
        self.assertFalse(User.objects.filter(username="yeni").exists())

    def test_login_and_logout(self):
        self.assertTrue(self.client.login(username="gonullu1", password=PASSWORD))
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)


class ProfileTests(BaseTestCase):
    def test_volunteer_can_select_skills(self):
        self.client.force_login(self.vol)
        response = self.client.post(reverse("profile"), {
            "first_name": "Ali", "last_name": "Veli", "email": "ali@example.com", "bio": "Merhaba",
            "skills": [self.skill_a.pk, self.skill_b.pk],
        })
        self.assertRedirects(response, reverse("profile"))
        self.assertEqual(UserSkill.objects.filter(user=self.vol).count(), 2)
        # Bir yeteneği kaldır
        self.client.post(reverse("profile"), {
            "first_name": "Ali", "last_name": "Veli", "email": "ali@example.com", "skills": [self.skill_a.pk],
        })
        self.assertEqual(
            list(UserSkill.objects.filter(user=self.vol).values_list("skill_id", flat=True)), [self.skill_a.pk]
        )

    def test_profile_email_must_be_unique(self):
        self.client.force_login(self.vol)
        response = self.client.post(reverse("profile"), {
            "first_name": "Ali", "last_name": "Veli", "email": "gonullu2@example.com",
        })
        self.assertEqual(response.status_code, 200)

    def test_organization_profile_page_loads(self):
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)


class RolePermissionTests(BaseTestCase):
    def test_volunteer_cannot_create_task(self):
        self.client.force_login(self.vol)
        self.assertEqual(self.client.get(reverse("task_create")).status_code, 403)

    def test_organization_can_open_task_form(self):
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("task_create")).status_code, 200)

    def test_org_cannot_edit_or_review_other_orgs_task(self):
        task = make_task(self.org)
        completion = TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="metin")
        self.client.force_login(self.org2)
        self.assertEqual(self.client.get(reverse("task_edit", args=[task.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("task_submissions", args=[task.pk])).status_code, 404)
        response = self.client.post(reverse("review_submission", args=[completion.pk]), {"decision": "approve"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(reverse("task_delete", args=[task.pk])).status_code, 403)

    def test_org_cannot_reach_admin_panel(self):
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("panel_users")).status_code, 403)
        self.assertEqual(self.client.get(reverse("panel_tasks")).status_code, 403)

    def test_admin_panel_access(self):
        make_task(self.org)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("panel_users")).status_code, 200)
        self.assertEqual(self.client.get(reverse("panel_tasks")).status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_volunteer_cannot_use_django_admin(self):
        self.client.force_login(self.vol)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_admin_can_toggle_user_and_close_task(self):
        task = make_task(self.org)
        self.client.force_login(self.admin)
        self.client.post(reverse("panel_user_toggle", args=[self.vol.pk]))
        self.vol.refresh_from_db()
        self.assertFalse(self.vol.is_active)
        self.client.post(reverse("task_toggle", args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, MicroTask.Status.CLOSED)

    def test_admin_cannot_deactivate_self(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("panel_user_toggle", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_dashboards_per_role(self):
        for user in [self.vol, self.org, self.admin]:
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)


class TaskManagementTests(BaseTestCase):
    def task_data(self, **overrides):
        data = {
            "title": "Yeni görev", "category": Category.objects.first().pk, "description": "Ne yapılacak",
            "task_content": "İçerik", "estimated_minutes": 10, "max_volunteers": 5, "deadline": "",
            "status": "open", "skills": [self.skill_a.pk],
        }
        data.update(overrides)
        return data

    def test_org_creates_task_with_skills(self):
        self.client.force_login(self.org)
        response = self.client.post(reverse("task_create"), self.task_data())
        task = MicroTask.objects.get(title="Yeni görev")
        self.assertRedirects(response, reverse("task_detail", args=[task.pk]))
        self.assertEqual(task.organization, self.org)
        self.assertEqual(list(task.required_skills), [self.skill_a])

    def test_task_validation(self):
        self.client.force_login(self.org)
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        for bad in [{"estimated_minutes": 0}, {"estimated_minutes": 500}, {"max_volunteers": 0},
                    {"deadline": yesterday}, {"title": ""}]:
            with self.subTest(bad=bad):
                response = self.client.post(reverse("task_create"), self.task_data(**bad))
                self.assertEqual(response.status_code, 200)
        self.assertEqual(MicroTask.objects.count(), 0)

    def test_org_edits_own_task_and_skills(self):
        task = make_task(self.org, skills=[self.skill_a])
        self.client.force_login(self.org)
        response = self.client.post(
            reverse("task_edit", args=[task.pk]),
            self.task_data(title="Güncel başlık", skills=[self.skill_b.pk]),
        )
        self.assertRedirects(response, reverse("task_detail", args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.title, "Güncel başlık")
        self.assertEqual(list(task.required_skills), [self.skill_b])

    def test_toggle_and_delete(self):
        task = make_task(self.org)
        self.client.force_login(self.org)
        self.client.post(reverse("task_toggle", args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, MicroTask.Status.CLOSED)
        self.client.post(reverse("task_delete", args=[task.pk]))
        self.assertFalse(MicroTask.objects.filter(pk=task.pk).exists())

    def test_toggle_requires_post(self):
        task = make_task(self.org)
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("task_toggle", args=[task.pk])).status_code, 405)

    def test_open_redirect_is_blocked(self):
        task = make_task(self.org)
        self.client.force_login(self.org)
        response = self.client.post(reverse("task_toggle", args=[task.pk]), {"next": "https://evil.example/"})
        self.assertRedirects(response, reverse("task_detail", args=[task.pk]))


class SubmissionWorkflowTests(BaseTestCase):
    def setUp(self):
        self.task = make_task(self.org, minutes=10, skills=[self.skill_a])

    def submit(self, user=None, text="Benim katkım burada."):
        self.client.force_login(user or self.vol)
        return self.client.post(reverse("task_detail", args=[self.task.pk]), {"submission_text": text})

    def review(self, completion, decision, feedback="", org=None):
        self.client.force_login(org or self.org)
        return self.client.post(
            reverse("review_submission", args=[completion.pk]), {"decision": decision, "feedback": feedback}
        )

    def test_volunteer_submits_contribution(self):
        response = self.submit()
        self.assertRedirects(response, reverse("task_detail", args=[self.task.pk]))
        completion = TaskCompletion.objects.get(task=self.task, volunteer=self.vol)
        self.assertEqual(completion.status, TaskCompletion.Status.SUBMITTED)

    def test_duplicate_submission_is_blocked(self):
        self.submit()
        self.submit(text="İkinci deneme, farklı metin.")
        self.assertEqual(TaskCompletion.objects.filter(task=self.task, volunteer=self.vol).count(), 1)
        self.assertEqual(TaskCompletion.objects.get(task=self.task).submission_text, "Benim katkım burada.")

    def test_too_short_submission_rejected(self):
        self.submit(text="ab")
        self.assertFalse(TaskCompletion.objects.exists())

    def test_organization_cannot_submit(self):
        self.client.force_login(self.org2)
        response = self.client.post(reverse("task_detail", args=[self.task.pk]), {"submission_text": "metin metin"})
        self.assertEqual(response.status_code, 403)

    def test_anonymous_submission_redirects_to_login(self):
        response = self.client.post(reverse("task_detail", args=[self.task.pk]), {"submission_text": "metin metin"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertFalse(TaskCompletion.objects.exists())

    def test_closed_task_rejects_submission(self):
        self.task.status = MicroTask.Status.CLOSED
        self.task.save()
        self.submit()
        self.assertFalse(TaskCompletion.objects.exists())

    def test_expired_task_rejects_submission(self):
        self.task.deadline = timezone.localdate() - timedelta(days=1)
        self.task.save()
        self.submit()
        self.assertFalse(TaskCompletion.objects.exists())

    def test_capacity_limit(self):
        self.task.max_volunteers = 1
        self.task.save()
        self.submit(self.vol)
        self.submit(self.vol2)
        self.assertEqual(TaskCompletion.objects.count(), 1)

    def test_approval_updates_metrics_and_badges(self):
        self.submit()
        completion = TaskCompletion.objects.get()
        self.review(completion, "approve", "Teşekkürler")
        completion.refresh_from_db()
        self.assertEqual(completion.status, TaskCompletion.Status.APPROVED)
        self.assertIsNotNone(completion.reviewed_at)
        impact = ImpactMetric.objects.get(user=self.vol)
        self.assertEqual((impact.tasks_completed, impact.minutes_contributed), (1, 10))
        self.assertTrue(UserBadge.objects.filter(user=self.vol, badge__name="İlk Adım").exists())
        self.assertFalse(UserBadge.objects.filter(user=self.vol, badge__name="30 Dakika Kulübü").exists())

    def test_minutes_badge_awarded(self):
        for i in range(3):
            task = make_task(self.org, title=f"T{i}", minutes=10)
            completion = TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="metin metin")
            self.review(completion, "approve")
        self.assertTrue(UserBadge.objects.filter(user=self.vol, badge__name="30 Dakika Kulübü").exists())
        self.assertEqual(ImpactMetric.objects.get(user=self.vol).minutes_contributed, 30)

    def test_review_twice_does_not_double_count(self):
        self.submit()
        completion = TaskCompletion.objects.get()
        self.review(completion, "approve")
        self.review(completion, "approve")
        self.assertEqual(ImpactMetric.objects.get(user=self.vol).tasks_completed, 1)

    def test_rejection_requires_feedback(self):
        self.submit()
        completion = TaskCompletion.objects.get()
        self.review(completion, "reject", feedback="")
        completion.refresh_from_db()
        self.assertEqual(completion.status, TaskCompletion.Status.SUBMITTED)

    def test_rejection_and_resubmission(self):
        self.submit()
        completion = TaskCompletion.objects.get()
        self.review(completion, "reject", feedback="Eksik kalmış.")
        completion.refresh_from_db()
        self.assertEqual(completion.status, TaskCompletion.Status.REJECTED)
        self.assertEqual(ImpactMetric.objects.get(user=self.vol).tasks_completed, 0)

        self.submit(text="Düzeltilmiş ve tamamlanmış katkı.")
        completion.refresh_from_db()
        self.assertEqual(completion.status, TaskCompletion.Status.SUBMITTED)
        self.assertEqual(completion.submission_text, "Düzeltilmiş ve tamamlanmış katkı.")
        self.assertEqual(completion.feedback, "")

    def test_rejected_submission_frees_capacity(self):
        self.task.max_volunteers = 1
        self.task.save()
        self.submit(self.vol)
        self.review(TaskCompletion.objects.get(volunteer=self.vol), "reject", feedback="Uygun değil")
        self.submit(self.vol2)
        self.assertTrue(TaskCompletion.objects.filter(volunteer=self.vol2).exists())

    def test_deleting_task_recalculates_impact(self):
        self.submit()
        self.review(TaskCompletion.objects.get(), "approve")
        self.assertEqual(ImpactMetric.objects.get(user=self.vol).tasks_completed, 1)
        self.client.force_login(self.org)
        self.client.post(reverse("task_delete", args=[self.task.pk]))
        self.assertEqual(ImpactMetric.objects.get(user=self.vol).tasks_completed, 0)

    def test_volunteer_pages_after_activity(self):
        self.submit()
        self.review(TaskCompletion.objects.get(), "approve")
        self.client.force_login(self.vol)
        for name in ["dashboard", "my_contributions", "badges"]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("task_submissions", args=[self.task.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("task_submissions", args=[self.task.pk]) + "?status=approved").status_code, 200)


class MatchingTests(BaseTestCase):
    def setUp(self):
        UserSkill.objects.create(user=self.vol, skill=self.skill_a)
        self.t_match = make_task(self.org, "Eşleşen", skills=[self.skill_a])
        self.t_other = make_task(self.org, "Eşleşmeyen", skills=[self.skill_b])
        self.t_both = make_task(self.org, "İkisi de", skills=[self.skill_a, self.skill_b])
        self.t_none = make_task(self.org, "Yeteneksiz")

    def test_recommended_only_contains_matching_tasks(self):
        titles = {t.title for t in services.recommended_tasks(self.vol)}
        self.assertEqual(titles, {"Eşleşen", "İkisi de"})

    def test_match_counts(self):
        tasks = {t.title: t for t in services.open_tasks(self.vol)}
        self.assertEqual((tasks["Eşleşen"].match_count, tasks["Eşleşen"].required_count), (1, 1))
        self.assertEqual((tasks["İkisi de"].match_count, tasks["İkisi de"].required_count), (1, 2))
        self.assertEqual(tasks["Eşleşmeyen"].match_count, 0)

    def test_more_matches_rank_higher(self):
        UserSkill.objects.create(user=self.vol, skill=self.skill_b)
        ranked = [t.title for t in services.recommended_tasks(self.vol)]
        self.assertEqual(ranked[0], "İkisi de")

    def test_recommendation_excludes_already_submitted_and_without_skills(self):
        TaskCompletion.objects.create(task=self.t_match, volunteer=self.vol, submission_text="metin metin")
        titles = {t.title for t in services.recommended_tasks(self.vol)}
        self.assertNotIn("Eşleşen", titles)
        self.assertEqual(services.recommended_tasks(self.vol2), [])

    def test_closed_tasks_are_not_recommended(self):
        self.t_match.status = MicroTask.Status.CLOSED
        self.t_match.save()
        titles = {t.title for t in services.recommended_tasks(self.vol)}
        self.assertNotIn("Eşleşen", titles)

    def test_task_list_recommended_sort_for_volunteer(self):
        self.client.force_login(self.vol)
        response = self.client.get(reverse("task_list"))
        first_two = {t.title for t in list(response.context["page"].object_list)[:2]}
        self.assertEqual(first_two, {"Eşleşen", "İkisi de"})


class TaskListFilterTests(BaseTestCase):
    def setUp(self):
        self.cat_a = Category.objects.get(name="Çeviri")
        self.cat_b = Category.objects.get(name="Redaksiyon")
        make_task(self.org, "Kısa çeviri", minutes=5, category=self.cat_a, skills=[self.skill_a])
        make_task(self.org, "Uzun redaksiyon", minutes=30, category=self.cat_b, skills=[self.skill_b])

    def titles(self, **params):
        response = self.client.get(reverse("task_list"), params)
        self.assertEqual(response.status_code, 200)
        return {t.title for t in response.context["page"].object_list}

    def test_no_filter(self):
        self.assertEqual(self.titles(), {"Kısa çeviri", "Uzun redaksiyon"})

    def test_search(self):
        self.assertEqual(self.titles(q="redaksiyon"), {"Uzun redaksiyon"})

    def test_category_filter(self):
        self.assertEqual(self.titles(category=self.cat_a.pk), {"Kısa çeviri"})

    def test_max_minutes_filter(self):
        self.assertEqual(self.titles(max_minutes=15), {"Kısa çeviri"})

    def test_skill_filter_keeps_required_counts(self):
        self.assertEqual(self.titles(skill=self.skill_b.pk), {"Uzun redaksiyon"})

    def test_garbage_params_do_not_crash(self):
        self.assertEqual(len(self.titles(category="abc", skill="x", max_minutes="-1", page="zzz")), 2)

    def test_closed_tasks_hidden_from_list(self):
        MicroTask.objects.filter(title="Kısa çeviri").update(status=MicroTask.Status.CLOSED)
        self.assertEqual(self.titles(), {"Uzun redaksiyon"})


class ManagementCommandTests(TestCase):
    def test_seed_basics_is_idempotent(self):
        call_command("seed_basics", stdout=StringIO())
        counts = (Category.objects.count(), SkillTag.objects.count(), Badge.objects.count())
        call_command("seed_basics", stdout=StringIO())
        self.assertEqual(counts, (Category.objects.count(), SkillTag.objects.count(), Badge.objects.count()))
        self.assertGreaterEqual(Badge.objects.count(), 5)

    def test_seed_demo(self):
        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(User.objects.filter(role=User.Role.ORGANIZATION).count(), 3)
        self.assertEqual(User.objects.filter(role=User.Role.VOLUNTEER).count(), 3)
        self.assertEqual(MicroTask.objects.count(), 7)
        ayse = User.objects.get(username="ayse")
        self.assertEqual(ImpactMetric.objects.get(user=ayse).tasks_completed, 1)
        self.assertTrue(UserBadge.objects.filter(user=ayse, badge__name="İlk Adım").exists())


class SecuritySafetyEthicsTests(BaseTestCase):
    """Yönergedeki güvenlik, hata dayanıklılığı ve gizlilik ölçütleri."""

    def _pending(self):
        task = make_task(self.org)
        return task, TaskCompletion.objects.create(task=task, volunteer=self.vol, submission_text="metin metin")

    def test_html_input_is_rejected(self):
        task = make_task(self.org)
        self.client.force_login(self.vol)
        response = self.client.post(reverse("task_detail", args=[task.pk]),
                                    {"submission_text": "<script>alert(1)</script>"})
        self.assertContains(response, "HTML etiketi")
        self.assertFalse(TaskCompletion.objects.exists())

    def test_sql_injection_attempt_is_harmless(self):
        make_task(self.org, title="Gizli kalmayan görev")
        response = self.client.get(reverse("task_list"), {"q": "' OR 1=1; DROP TABLE users; --"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].paginator.count, 0)
        self.assertTrue(User.objects.exists())

    def test_csp_header(self):
        self.assertIn("script-src 'self'", self.client.get(reverse("home"))["Content-Security-Policy"])

    def test_failed_review_is_rolled_back(self):
        task, completion = self._pending()
        self.client.force_login(self.org)
        with self.settings(SIMULATE_DB_FAILURE=True), self.assertLogs("hub", "ERROR"):
            response = self.client.post(reverse("review_submission", args=[completion.pk]),
                                        {"decision": "approve"}, follow=True)
        self.assertContains(response, "Değerlendirme kaydedilemedi")
        completion.refresh_from_db()
        self.assertEqual(completion.status, TaskCompletion.Status.SUBMITTED)

    def test_database_outage_returns_friendly_503(self):
        with mock.patch("hub.views.services.available_tasks", side_effect=OperationalError("kapalı")), \
                self.assertLogs("hub", "ERROR"):
            response = self.client.get(reverse("task_list"))
        self.assertContains(response, "veritabanına ulaşılamıyor", status_code=503)

    def test_password_is_hashed_with_argon2(self):
        self.assertTrue(self.vol.password.startswith("argon2"))

    def test_email_is_masked_in_admin_panel(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("panel_users"))
        self.assertContains(response, "g***@example.com")
        self.assertNotContains(response, "gonullu1@example.com")

    def test_account_deletion_requires_password(self):
        self.client.force_login(self.vol)
        self.client.post(reverse("account_delete"), {"password": "yanlis"})
        self.assertTrue(User.objects.filter(pk=self.vol.pk).exists())
        self.client.post(reverse("account_delete"), {"password": PASSWORD})
        self.assertFalse(User.objects.filter(pk=self.vol.pk).exists())

    def test_deleting_organization_updates_volunteer_stats(self):
        _, completion = self._pending()
        completion.status = TaskCompletion.Status.APPROVED
        completion.save()
        services.recalculate_impact(self.vol)
        self.client.force_login(self.org)
        self.client.post(reverse("account_delete"), {"password": PASSWORD})
        self.assertEqual(services.get_impact(self.vol).tasks_completed, 0)

    def test_registration_requires_privacy_consent(self):
        response = self.client.post(reverse("register"), {
            "username": "yeni", "email": "yeni@example.com", "role": "volunteer",
            "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertIn("privacy_consent", response.context["form"].errors)
