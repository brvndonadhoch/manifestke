"""GDPR tooling: export everything held about one email address, or erase it.

Scope is one organization (and optionally one event), because an organizer is the data controller for
their own events. Erasing anonymises rather than deletes rows, so event totals and order history stay
consistent: the person's answers and address are wiped, their places are released."""
import logging
from collections import Counter

from django.db import transaction
from django.db.models import F

from events import storage
from events.models import Event
from events.public import invalidate_public_event

from .export_format import build_columns, format_answer
from .models import EmailLog, Order, Registration

logger = logging.getLogger(__name__)
ERASED_ADDRESS = "erased@invalid.example"


def _scope(org, email, event_id):
    regs = Registration.objects.filter(event__organization=org, email=email)
    orders = Order.objects.filter(event__organization=org, buyer_email=email)
    if event_id is not None:
        regs, orders = regs.filter(event_id=event_id), orders.filter(event_id=event_id)
    return regs, orders


def _labelled(section, schema, answers):
    cols = build_columns([schema[section]])
    return [{"label": c["label"], "value": format_answer(c, answers.get(c["key"]))} for c in cols]


def normalise(email):
    return (email or "").strip().lower()


def export_person(org, email, event_id=None):
    email = normalise(email)
    regs, orders = _scope(org, email, event_id)
    return {
        "email": email,
        "registrations": [
            {
                "event": {"id": r.event_id, "name": r.event.name, "slug": r.event.slug},
                "ticket_code": r.ticket_code, "status": r.status, "registered_at": r.created_at,
                "checked_in_at": r.checked_in_at, "answers": r.answers,
                "answers_labelled": _labelled("participant", r.form_version.schema, r.answers),
            }
            for r in regs.select_related("event", "form_version").order_by("id")
        ],
        "orders_as_buyer": [
            {
                "event": {"id": o.event_id, "name": o.event.name, "slug": o.event.slug},
                "order_id": o.pk, "ticket_count": o.ticket_count, "placed_at": o.created_at,
                "buyer_answers": o.buyer_answers,
                "buyer_answers_labelled": _labelled("buyer", o.form_version.schema, o.buyer_answers),
            }
            for o in orders.select_related("event", "form_version").order_by("id")
        ],
        "emails_sent": EmailLog.objects.filter(to_email=email, order__event__organization=org).count(),
    }


def _upload_keys(answers):
    return [v for v in answers.values() if isinstance(v, str) and v.startswith("uploads/")]


def erase_person(org, email, event_id=None):
    """Returns counts only. Safe to repeat: a second call finds nothing."""
    email = normalise(email)
    file_keys, event_slugs = [], set()
    with transaction.atomic():
        regs, orders = _scope(org, email, event_id)
        regs, orders = list(regs.select_related("event")), list(orders.select_related("event"))

        released = Counter(r.event_id for r in regs if r.status == Registration.Status.CONFIRMED)
        for r in regs:
            file_keys += _upload_keys(r.answers)
            event_slugs.add(r.event.slug)
        for o in orders:
            file_keys += _upload_keys(o.buyer_answers)
            event_slugs.add(o.event.slug)

        reg_ids, order_ids = [r.pk for r in regs], [o.pk for o in orders]
        Registration.objects.filter(pk__in=reg_ids).update(
            answers={}, email="", status=Registration.Status.CANCELLED, checked_in_at=None
        )
        for eid, n in released.items():
            Event.objects.filter(pk=eid, registered_count__gte=n).update(registered_count=F("registered_count") - n)
        Order.objects.filter(pk__in=order_ids).update(buyer_answers={}, buyer_email="")
        touched = set(order_ids) | {r.order_id for r in regs}
        for order in Order.objects.filter(pk__in=touched):
            if not order.registrations.filter(status=Registration.Status.CONFIRMED).exists():
                Order.objects.filter(pk=order.pk).update(status=Order.Status.CANCELLED)
        logs = EmailLog.objects.filter(to_email=email, order__event__organization=org)
        if event_id is not None:
            logs = logs.filter(order__event_id=event_id)
        emails = logs.update(to_email=ERASED_ADDRESS, error="")

    for slug in event_slugs:
        invalidate_public_event(slug)
    deleted_files = 0
    if file_keys and storage.is_configured():
        for key in file_keys:
            try:
                storage.delete_key(key)
                deleted_files += 1
            except Exception:
                logger.warning("Could not delete uploaded file %s", key, exc_info=True)
    return {"registrations": len(regs), "orders": len(orders), "email_logs": emails, "files_deleted": deleted_files}
