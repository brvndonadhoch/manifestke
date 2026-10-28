from django.db import transaction
from django.utils.text import slugify

from .models import Event, Form
from .schema import default_schema

RESERVED_SLUGS = {
    "admin", "api", "static", "assets", "media", "healthz", "login", "register",
    "events", "dashboard", "e", "www",
}


def unique_slug(name):
    base = slugify(name)[:60] or "event"
    slug, n = base, 2
    while slug in RESERVED_SLUGS or Event.objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def ensure_form(event, created_by=None):
    """Every event must have a form with at least one version.

    Repairs events created outside create_event() (for example in the Django admin, or by an import),
    so nothing downstream ever has to cope with a missing form."""
    try:
        form = event.form
    except Form.DoesNotExist:
        form = None
    if form is not None and form.current_version > 0:
        return form
    with transaction.atomic():
        form, _ = Form.objects.get_or_create(event=event)
        if form.current_version == 0:
            form.add_version(default_schema(), created_by)
    return form


def create_event(organization, created_by=None, **fields):
    """Create an event together with its form and the default form version 1."""
    fields.setdefault("slug", unique_slug(fields["name"]))
    with transaction.atomic():
        event = Event.objects.create(organization=organization, **fields)
        form = Form.objects.create(event=event)
        form.add_version(default_schema(), created_by)
    return event


def duplicate_event(event, created_by=None, name=None):
    """Draft copy of an event: same settings and current form, no registrations.

    The cover image key is shared with the original (the S3 object is not copied).
    """
    source_form = ensure_form(event, created_by)
    schema = source_form.versions.get(version=source_form.current_version).schema
    new_name = (name or f"Copy of {event.name}")[:200]
    with transaction.atomic():
        copy = Event.objects.create(
            organization=event.organization,
            name=new_name,
            slug=unique_slug(new_name),
            status=Event.Status.DRAFT,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            timezone=event.timezone,
            location=event.location,
            cover_image_key=event.cover_image_key,
            capacity=event.capacity,
            max_tickets_per_order=event.max_tickets_per_order,
        )
        form = Form.objects.create(event=copy, name=source_form.name)
        form.add_version(schema, created_by)
    return copy
