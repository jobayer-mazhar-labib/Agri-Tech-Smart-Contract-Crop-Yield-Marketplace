from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import AgentProfile, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "full_name", "role", "is_active", "date_joined")
    list_filter = ("role", "is_active")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Agri-Tech", {"fields": ("role", "full_name", "phone", "organization")}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("Agri-Tech", {"fields": ("role", "full_name", "phone")}),
    )


@admin.register(AgentProfile)
class AgentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "region", "approval_status", "reviewed_at")
    list_filter = ("approval_status", "region")
