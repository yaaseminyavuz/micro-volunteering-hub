from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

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
from .privacy import mask_email


@admin.register(User)
class HubUserAdmin(UserAdmin):
    list_display = ("username", "masked_email", "role", "organization_name", "is_active", "date_joined")
    list_filter = ("role", "is_active")
    search_fields = ("username", "email", "organization_name", "first_name", "last_name")
    fieldsets = UserAdmin.fieldsets + (("Micro-Volunteering Hub", {"fields": ("role", "organization_name", "bio")}),)
    @admin.display(description="E-posta")
    def masked_email(self, obj):
        return mask_email(obj.email)

    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Micro-Volunteering Hub", {"fields": ("email", "role", "organization_name")}),
    )


class TaskSkillInline(admin.TabularInline):
    model = TaskSkill
    extra = 1


@admin.register(MicroTask)
class MicroTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "category", "estimated_minutes", "status", "deadline", "created_at")
    list_filter = ("status", "category")
    search_fields = ("title", "description", "organization__organization_name", "organization__username")
    inlines = [TaskSkillInline]


@admin.register(TaskCompletion)
class TaskCompletionAdmin(admin.ModelAdmin):
    list_display = ("task", "volunteer", "status", "submitted_at", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("task__title", "volunteer__username")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name",)


@admin.register(SkillTag)
class SkillTagAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ("icon", "name", "metric", "threshold")
    list_filter = ("metric",)


@admin.register(ImpactMetric)
class ImpactMetricAdmin(admin.ModelAdmin):
    list_display = ("user", "tasks_completed", "minutes_contributed", "updated_at")


admin.site.register(UserSkill)
admin.site.register(TaskSkill)
admin.site.register(UserBadge)
