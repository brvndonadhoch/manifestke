import secrets

from django.db import models
from django.db.models import Q

TICKET_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
TICKET_LENGTH = 10


def generate_ticket_code():
    return "".join(secrets.choice(TICKET_ALPHABET) for _ in range(TICKET_LENGTH))


class Order(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="orders")
    form_version = models.ForeignKey("events.FormVersion", on_delete=models.PROTECT, related_name="orders")
    buyer_answers = models.JSONField(default=dict)
    buyer_email = models.EmailField(blank=True)
    ticket_count = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    idempotency_key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "idempotency_key"], name="uniq_order_idempotency"),
        ]
        indexes = [
            models.Index(fields=["event", "buyer_email"]),
            models.Index(fields=["event", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        self.buyer_email = (self.buyer_email or "").strip().lower()
        super().save(*args, **kwargs)


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="registrations")
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="registrations")
    form_version = models.ForeignKey("events.FormVersion", on_delete=models.PROTECT, related_name="registrations")
    answers = models.JSONField(default=dict)
    email = models.EmailField(blank=True)
    ticket_code = models.CharField(max_length=TICKET_LENGTH, unique=True, default=generate_ticket_code)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # One active registration per participant email per event (blank emails exempt).
            models.UniqueConstraint(
                fields=["event", "email"],
                condition=Q(status="confirmed") & ~Q(email=""),
                name="uniq_active_email_per_event",
            ),
        ]
        indexes = [
            models.Index(fields=["event", "status"]),
            models.Index(fields=["event", "email"]),
            models.Index(fields=["event", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    def get_organization(self):
        return self.event.organization


class EmailLog(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.CASCADE, related_name="email_logs")
    registration = models.ForeignKey(
        Registration, null=True, blank=True, on_delete=models.CASCADE, related_name="email_logs"
    )
    template = models.CharField(max_length=64)
    to_email = models.EmailField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    provider_message_id = models.CharField(max_length=128, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"])]


class ExportJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    class Format(models.TextChoices):
        CSV = "csv", "CSV"
        XLSX = "xlsx", "Excel"

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="exports")
    requested_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    format = models.CharField(max_length=4, choices=Format.choices)
    filters = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    file_key = models.CharField(max_length=300, blank=True)  # S3 key, or a path relative to EXPORT_LOCAL_DIR
    row_count = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["event", "-created_at"])]
