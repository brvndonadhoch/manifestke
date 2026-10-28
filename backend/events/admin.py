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


admin.site.register(Form)
admin.site.register(FormVersion)
