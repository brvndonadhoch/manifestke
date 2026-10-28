from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "is_staff", "otp_enabled")
    search_fields = ("email", "full_name")
    exclude = ("otp_secret", "password")
