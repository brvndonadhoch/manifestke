"""The public (attendee-facing) view of an event, cached briefly. The write path never reads this cache."""
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from . import storage
from .models import Event
from .services import ensure_form


def _key(slug):
    return f"pub:event:{slug}"


def public_cover_url(key):
    if not key:
        return None
    if settings.PUBLIC_MEDIA_BASE_URL:
        return f"{settings.PUBLIC_MEDIA_BASE_URL}/{key}"
    return storage.cover_url(key)


def build_public_payload(event):
    form = ensure_form(event)
    version = form.versions.get(version=form.current_version)
    remaining = None if event.capacity is None else max(0, event.capacity - event.registered_count)
    if event.ends_at <= timezone.now():
        status = "closed"
    elif remaining == 0:
        status = "sold_out"
    else:
        status = "open"
    max_tickets = event.max_tickets_per_order if remaining is None else min(event.max_tickets_per_order, remaining)
    return {
        "slug": event.slug,
        "name": event.name,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "timezone": event.timezone,
        "location": event.location,
        "cover_image_url": public_cover_url(event.cover_image_key),
        "status": status,
        "max_tickets": max_tickets,
        "form": {"version": version.version, "schema": version.schema},
        "turnstile_site_key": settings.TURNSTILE_SITE_KEY or None,
    }


def get_public_payload(slug):
    """Payload for a published event, or None. Served from cache for PUBLIC_EVENT_CACHE_SECONDS."""
    payload = cache.get(_key(slug))
    if payload is not None:
        return payload
    event = Event.objects.select_related("form").filter(slug=slug, status=Event.Status.PUBLISHED).first()
    if event is None:
        return None
    payload = build_public_payload(event)
    cache.set(_key(slug), payload, settings.PUBLIC_EVENT_CACHE_SECONDS)
    return payload


def invalidate_public_event(*slugs):
    cache.delete_many([_key(s) for s in set(slugs) if s])
