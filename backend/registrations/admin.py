from django.contrib import admin

from .models import EmailLog, ExportJob, Order, Registration


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "event", "buyer_email", "ticket_count", "status", "created_at")
    list_filter = ("status", "event")
    search_fields = ("buyer_email", "idempotency_key")
    readonly_fields = ("created_at",)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("ticket_code", "email", "event", "status", "checked_in_at", "created_at")
    list_filter = ("status", "event")
    search_fields = ("ticket_code", "email")
    readonly_fields = ("created_at",)


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ("to_email", "template", "status", "attempts", "created_at", "sent_at")
    list_filter = ("status", "template")
    search_fields = ("to_email",)
    readonly_fields = ("created_at",)


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = ("id", "event", "format", "status", "row_count", "created_at")
    list_filter = ("status", "format")
    readonly_fields = ("created_at",)
