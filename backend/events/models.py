from django.conf import settings
from django.db import models, transaction
from django.db.models import F, Q

from .schema import validate_schema


class EventQuerySet(models.QuerySet):
    def for_user(self, user, min_role="viewer"):
        """Only events in organizations where the user has at least `min_role`."""
        from organizations.services import org_ids_for_user

        return self.filter(organization_id__in=org_ids_for_user(user, min_role))


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="events")
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)  # mini-site URL
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    timezone = models.CharField(max_length=64, default="UTC")
    location = models.CharField(max_length=255, blank=True)
    cover_image_key = models.CharField(max_length=500, blank=True)  # S3 object key (phase b)
    capacity = models.PositiveIntegerField(null=True, blank=True)  # null = unlimited
    registered_count = models.PositiveIntegerField(default=0)
    max_tickets_per_order = models.PositiveSmallIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(ends_at__gt=F("starts_at")), name="event_ends_after_start"),
            models.CheckConstraint(
                check=Q(capacity__isnull=True) | Q(registered_count__lte=F("capacity")),
                name="event_not_oversold",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["status", "starts_at"]),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.slug = self.slug.strip().lower()
        super().save(*args, **kwargs)

    def get_organization(self):
        return self.organization


class Form(models.Model):
    event = models.OneToOneField(Event, on_delete=models.CASCADE, related_name="form")
    name = models.CharField(max_length=150, default="Registration form")  # back-office only
    current_version = models.PositiveIntegerField(default=0)

    def get_organization(self):
        return self.event.organization

    def add_version(self, schema, user=None):
        """Append a new immutable version and make it current."""
        validate_schema(schema)
        with transaction.atomic():
            locked = Form.objects.select_for_update().get(pk=self.pk)
            number = locked.current_version + 1
            version = FormVersion.objects.create(form=locked, version=number, schema=schema, created_by=user)
            locked.current_version = number
            locked.save(update_fields=["current_version"])
        self.current_version = number
        return version


class FormVersion(models.Model):
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    schema = models.JSONField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["form", "version"], name="uniq_form_version")]
        ordering = ["version"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Form versions are immutable; create a new version instead.")
        validate_schema(self.schema)
        super().save(*args, **kwargs)
