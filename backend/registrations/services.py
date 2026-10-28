import logging

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from events import storage
from events.models import Event
from events.public import invalidate_public_event
from events.services import ensure_form

from . import validation
from .models import Order, Registration
from .tasks import send_order_confirmation

logger = logging.getLogger(__name__)
NEAR_SOLD_OUT = 25  # refresh the cached public page on every order once this few places remain


class Rejected(Exception):
    """A request that must be answered with a specific HTTP status and JSON body."""

    def __init__(self, status, body):
        super().__init__(body.get("detail", body.get("code", "")))
        self.status = status
        self.body = body


def form_schema(form):
    """(version row id, schema). Form versions are immutable, so this cache entry never goes stale."""
    key = f"formschema:{form.pk}:{form.current_version}"
    hit = cache.get(key)
    if hit is None:
        v = form.versions.get(version=form.current_version)
        hit = {"id": v.pk, "schema": v.schema}
        cache.set(key, hit, 3600)
    return hit


def holder_name(answers):
    parts = [answers.get("first_name"), answers.get("last_name")]
    return " ".join(p for p in parts if isinstance(p, str) and p)


def event_card(event):
    return {"slug": event.slug, "name": event.name, "starts_at": event.starts_at, "ends_at": event.ends_at,
            "timezone": event.timezone, "location": event.location}


def _payload(event, buyer_email, registrations):
    return {
        "buyer_email": buyer_email,
        "registrations": [{"ticket_code": r.ticket_code, "name": holder_name(r.answers)} for r in registrations],
        "event": event_card(event),
    }


def _email(answers):
    return (answers.get("email") or "").strip().lower() if isinstance(answers.get("email"), str) else ""


def _file_keys(fields, answers):
    return [answers[f["key"]] for f in fields if f["type"] == "file" and answers.get(f["key"])]


def _enqueue_confirmation(order_id):
    try:
        send_order_confirmation.delay(order_id)
    except Exception:  # the order is already committed; a sweeper in phase (e) re-sends unsent ones
        logger.exception("Could not queue confirmation for order %s", order_id)


def _after_commit(event_id, order_id):
    _enqueue_confirmation(order_id)
    row = Event.objects.filter(pk=event_id).values_list("slug", "capacity", "registered_count").first()
    if row and row[1] is not None and row[1] - row[2] <= NEAR_SOLD_OUT:
        invalidate_public_event(row[0])


def register(event, participants, buyer_raw, key, *, human_check):
    """Validate and store one order. Returns (payload, created).

    Order of work matters: replay check first (so a retry never needs a fresh Turnstile token),
    then cheap CPU validation, then Turnstile, then the database. Capacity is enforced by one
    conditional UPDATE inside the transaction, so concurrent orders can never oversell.
    """
    existing = Order.objects.filter(event=event, idempotency_key=key).first()
    if existing:
        regs = list(existing.registrations.order_by("id"))
        return _payload(event, existing.buyer_email, regs), False

    if event.status != Event.Status.PUBLISHED:
        raise Rejected(404, {"code": "not_found", "detail": "Event not found."})
    if event.ends_at <= timezone.now():
        raise Rejected(409, {"code": "registration_closed", "detail": "Registration for this event has closed."})

    n = len(participants)
    if not 1 <= n <= event.max_tickets_per_order:
        raise Rejected(400, {"code": "validation_error",
                             "detail": f"You can register between 1 and {event.max_tickets_per_order} people per order."})

    fv = form_schema(ensure_form(event))
    schema = fv["schema"]
    ctx = {"upload_prefix": f"uploads/{event.pk}/"}

    cleaned_p, errors_p = [], []
    for raw in participants:
        c, e = validation.clean_answers(schema["participant"], raw, ctx)
        cleaned_p.append(c)
        errors_p.append(e)
    cleaned_b, errors_b = validation.clean_answers(schema["buyer"], buyer_raw, ctx)

    # Cross-field rules
    if "confirmation_email" in cleaned_b and "email" in cleaned_b and "confirmation_email" not in errors_b:
        if cleaned_b["confirmation_email"].lower() != cleaned_b["email"].lower():
            errors_b["confirmation_email"] = "The email addresses do not match."
    seen = {}
    for i, c in enumerate(cleaned_p):
        addr = _email(c)
        if addr and "email" not in errors_p[i]:
            if addr in seen:
                errors_p[i]["email"] = "This email is already used by another participant in this order."
            seen[addr] = i
    if errors_b or any(errors_p):
        raise Rejected(400, {"code": "validation_error", "buyer": errors_b, "participants": errors_p})

    if not human_check():
        raise Rejected(403, {"code": "turnstile_failed", "detail": "Verification failed. Please try again."})

    file_keys = [k for c in cleaned_p for k in _file_keys(schema["participant"], c)]
    file_keys += _file_keys(schema["buyer"], cleaned_b)
    if file_keys:
        if not storage.is_configured():
            raise Rejected(400, {"code": "validation_error", "detail": "File uploads are not available."})
        if not all(storage.object_exists(k) for k in file_keys):
            raise Rejected(400, {"code": "validation_error", "detail": "An uploaded file could not be found. Upload it again."})

    emails = {a for a in (_email(c) for c in cleaned_p) if a}
    if emails:
        taken = set(Registration.objects.filter(
            event=event, status=Registration.Status.CONFIRMED, email__in=emails
        ).values_list("email", flat=True))
        if taken:
            raise _duplicate(cleaned_p, taken)

    for attempt in range(3):
        try:
            with transaction.atomic():
                updated = (
                    Event.objects.filter(pk=event.pk, status=Event.Status.PUBLISHED)
                    .filter(Q(capacity__isnull=True) | Q(registered_count__lte=F("capacity") - n))
                    .update(registered_count=F("registered_count") + n)
                )
                if not updated:
                    raise Rejected(409, {"code": "sold_out", "detail": "Sorry, there are not enough places left."})
                order = Order.objects.create(
                    event=event, form_version_id=fv["id"], buyer_answers=cleaned_b,
                    buyer_email=_email(cleaned_b), ticket_count=n, idempotency_key=key,
                )
                regs = [
                    Registration(order=order, event=event, form_version_id=fv["id"], answers=c, email=_email(c))
                    for c in cleaned_p
                ]
                Registration.objects.bulk_create(regs)
                transaction.on_commit(lambda: _after_commit(event.pk, order.pk))
            return _payload(event, order.buyer_email, regs), True
        except IntegrityError:
            replay = Order.objects.filter(event=event, idempotency_key=key).first()
            if replay:  # a concurrent identical request won the race
                return _payload(event, replay.buyer_email, list(replay.registrations.order_by("id"))), False
            taken = set(Registration.objects.filter(
                event=event, status=Registration.Status.CONFIRMED, email__in=emails
            ).values_list("email", flat=True)) if emails else set()
            if taken:
                raise _duplicate(cleaned_p, taken)
            logger.warning("Unexpected integrity error while registering (attempt %s)", attempt + 1, exc_info=True)
    raise Rejected(409, {"code": "conflict", "detail": "Could not complete the registration. Please try again."})


def _duplicate(cleaned_p, taken):
    errors = [
        {"email": "This email is already registered for this event."} if _email(c) in taken else {}
        for c in cleaned_p
    ]
    return Rejected(409, {"code": "duplicate_email", "buyer": {}, "participants": errors,
                          "detail": "Someone with this email is already registered for this event."})
