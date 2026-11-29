"""
Micro-Volunteering Hub veri modeli.

Öneri raporundaki 8 tablo (Users, Micro_Tasks, Skill_Tags, User_Skills, Task_Skills,
Task_Completions, Impact_Metrics, Badges) birebir uygulanmıştır. Ek olarak yönetici
tarafından yönetilen kategoriler (Categories) ve kazanılan rozetleri tutan
User_Badges tablosu bulunur.
"""
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    """Kullanıcı: profil, giriş bilgileri ve hesap rolü (Users)."""

    class Role(models.TextChoices):
        VOLUNTEER = "volunteer", "Gönüllü"
        ORGANIZATION = "organization", "Kurum"
        ADMIN = "admin", "Yönetici"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VOLUNTEER)
    organization_name = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True)

    class Meta:
        db_table = "users"

    def save(self, *args, **kwargs):
        # Süper kullanıcılar her zaman yöneticidir; panele giriş yetkisi (is_staff) role bağlıdır.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.role == self.Role.ADMIN or self.is_superuser
        super().save(*args, **kwargs)

    @property
    def is_volunteer(self):
        return self.role == self.Role.VOLUNTEER

    @property
    def is_organization(self):
        return self.role == self.Role.ORGANIZATION

    @property
    def is_platform_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def display_name(self):
        if self.is_organization and self.organization_name:
            return self.organization_name
        return self.get_full_name().strip() or self.username

    def __str__(self):
        return self.display_name


class Category(models.Model):
    """Görev kategorisi (yönetici tarafından yönetilir)."""

    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "categories"
        ordering = ["name"]
        verbose_name = "Kategori"
        verbose_name_plural = "Kategoriler"

    def __str__(self):
        return self.name


class SkillTag(models.Model):
    """Yetenek etiketi: çeviri, redaksiyon vb. (Skill_Tags)."""

    name = models.CharField(max_length=60, unique=True)

    class Meta:
        db_table = "skill_tags"
        ordering = ["name"]
        verbose_name = "Yetenek"
        verbose_name_plural = "Yetenekler"

    def __str__(self):
        return self.name


class UserSkill(models.Model):
    """Kullanıcı <-> Yetenek çoka-çok ilişkisi (User_Skills)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_skills")
    skill = models.ForeignKey(SkillTag, on_delete=models.CASCADE, related_name="user_skills")

    class Meta:
        db_table = "user_skills"
        constraints = [
            models.UniqueConstraint(fields=["user", "skill"], name="unique_user_skill"),
        ]
        verbose_name = "Kullanıcı yeteneği"
        verbose_name_plural = "Kullanıcı yetenekleri"

    def __str__(self):
        return f"{self.user} - {self.skill}"


class MicroTask(models.Model):
    """Kurumların yayınladığı kısa dijital görev (Micro_Tasks)."""

    class Status(models.TextChoices):
        OPEN = "open", "Açık"
        CLOSED = "closed", "Kapalı"

    organization = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tasks")
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks"
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    task_content = models.TextField(blank=True)
    estimated_minutes = models.PositiveSmallIntegerField(default=10)
    deadline = models.DateField(null=True, blank=True)
    max_volunteers = models.PositiveSmallIntegerField(default=10)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "micro_tasks"
        ordering = ["-created_at"]
        verbose_name = "Mikro görev"
        verbose_name_plural = "Mikro görevler"

    def __str__(self):
        return self.title

    @property
    def is_expired(self):
        return self.deadline is not None and self.deadline < timezone.localdate()

    @property
    def active_participants(self):
        """Reddedilmemiş (bekleyen + onaylı) katılım sayısı."""
        annotated = getattr(self, "participant_count", None)
        if annotated is not None:
            return annotated
        return self.completions.filter(
            status__in=[TaskCompletion.Status.SUBMITTED, TaskCompletion.Status.APPROVED]
        ).count()

    @property
    def spots_left(self):
        return max(self.max_volunteers - self.active_participants, 0)

    @property
    def accepts_submissions(self):
        return self.status == self.Status.OPEN and not self.is_expired and self.spots_left > 0

    @property
    def state_label(self):
        """Kullanıcıya gösterilecek özet durum."""
        if self.status == self.Status.CLOSED:
            return "Kapalı"
        if self.is_expired:
            return "Süresi doldu"
        if self.spots_left <= 0:
            return "Kontenjan doldu"
        return "Açık"

    @property
    def required_skills(self):
        return SkillTag.objects.filter(task_skills__task=self)


class TaskSkill(models.Model):
    """Görev <-> Gerekli yetenek çoka-çok ilişkisi (Task_Skills)."""

    task = models.ForeignKey(MicroTask, on_delete=models.CASCADE, related_name="task_skills")
    skill = models.ForeignKey(SkillTag, on_delete=models.CASCADE, related_name="task_skills")

    class Meta:
        db_table = "task_skills"
        constraints = [
            models.UniqueConstraint(fields=["task", "skill"], name="unique_task_skill"),
        ]
        verbose_name = "Görev yeteneği"
        verbose_name_plural = "Görev yetenekleri"

    def __str__(self):
        return f"{self.task} - {self.skill}"


class TaskCompletion(models.Model):
    """Gönüllü <-> Görev katılımı, teslim ve onay durumu (Task_Completions)."""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "İnceleme bekliyor"
        APPROVED = "approved", "Onaylandı"
        REJECTED = "rejected", "Reddedildi"

    task = models.ForeignKey(MicroTask, on_delete=models.CASCADE, related_name="completions")
    volunteer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="completions")
    submission_text = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    feedback = models.TextField(blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "task_completions"
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(fields=["task", "volunteer"], name="unique_completion_per_task_volunteer"),
        ]
        verbose_name = "Görev katılımı"
        verbose_name_plural = "Görev katılımları"

    def __str__(self):
        return f"{self.volunteer} -> {self.task} ({self.get_status_display()})"


class ImpactMetric(models.Model):
    """Gönüllünün onaylanmış katkı istatistikleri (Impact_Metrics)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="impact")
    tasks_completed = models.PositiveIntegerField(default=0)
    minutes_contributed = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "impact_metrics"
        verbose_name = "Etki ölçümü"
        verbose_name_plural = "Etki ölçümleri"

    @property
    def hours_display(self):
        hours, minutes = divmod(self.minutes_contributed, 60)
        if hours:
            return f"{hours} sa {minutes} dk"
        return f"{minutes} dk"

    def __str__(self):
        return f"{self.user}: {self.tasks_completed} görev / {self.minutes_contributed} dk"


class Badge(models.Model):
    """Başarı rozeti tanımı (Badges)."""

    class Metric(models.TextChoices):
        TASKS = "tasks", "Onaylanan görev sayısı"
        MINUTES = "minutes", "Katkı süresi (dakika)"

    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=200)
    icon = models.CharField(max_length=8, default="⭐")
    metric = models.CharField(max_length=10, choices=Metric.choices, default=Metric.TASKS)
    threshold = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "badges"
        ordering = ["metric", "threshold"]
        verbose_name = "Rozet"
        verbose_name_plural = "Rozetler"

    def __str__(self):
        return f"{self.icon} {self.name}"


class UserBadge(models.Model):
    """Kullanıcının kazandığı rozetler (User_Badges)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_badges")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="awards")
    awarded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_badges"
        ordering = ["-awarded_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "badge"], name="unique_user_badge"),
        ]
        verbose_name = "Kazanılan rozet"
        verbose_name_plural = "Kazanılan rozetler"

    def __str__(self):
        return f"{self.user} - {self.badge}"
