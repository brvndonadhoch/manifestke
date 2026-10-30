from django.contrib import admin

from .models import Event, Form, FormVersion
from .services import ensure_form


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "status", "organization", "starts_at", "registered_count", "capacity")
    list_filter = ("status", "organization")
    search_fields = ("name", "slug")
    readonly_fields = ("registered_count",)
    prepopulated_fields = {"slug": ("name",)}

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        ensure_form(obj, request.user)  # events made here get their form and first version too


@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ("event", "name", "current_version")
    search_fields = ("event__name", "name")


@admin.register(FormVersion)
class FormVersionAdmin(admin.ModelAdmin):
    """Versions are immutable (saving one raises an error), so the admin only shows them."""

    list_display = ("form", "version", "created_by", "created_at")
    list_filter = ("form__event",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
