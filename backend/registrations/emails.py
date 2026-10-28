import io
import logging
from email.mime.image import MIMEImage
from zoneinfo import ZoneInfo

import segno
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import connection, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailLog, Order, Registration
from .services import holder_name

logger = logging.getLogger(__name__)

ORDER_CONFIRMATION = "order_confirmation"
PARTICIPANT_TICKET = "participant_ticket"


def qr_png(code, scale=6):
    """PNG bytes of a QR code containing the ticket code (what the door scanner reads)."""
    buf = io.BytesIO()
    segno.make(code, error="m").save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def _when(event):
    tz = ZoneInfo(event.timezone)
    start, end = event.starts_at.astimezone(tz), event.ends_at.astimezone(tz)
    fmt = "%A %d %B %Y, %H:%M"
    return f"{start.strftime(fmt)} to {end.strftime('%H:%M') if start.date() == end.date() else end.strftime(fmt)} ({event.timezone})"


def build_message(log):
    order = log.order
    event = order.event
    if log.template == ORDER_CONFIRMATION:
        regs = list(order.registrations.filter(status=Registration.Status.CONFIRMED).order_by("id"))
    else:
        regs = [r for r in [log.registration] if r is not None and r.status == Registration.Status.CONFIRMED]
    if not regs:
        raise ValueError("No active tickets to send.")

    tickets = [{"code": r.ticket_code, "name": holder_name(r.answers), "cid": f"qr-{r.ticket_code}"} for r in regs]
    context = {"event": event, "when": _when(event), "tickets": tickets, "multiple": len(tickets) > 1}
    subject = " ".join(f"Your {'tickets' if len(tickets) > 1 else 'ticket'} for {event.name}".split())[:150]
    text = render_to_string(f"registrations/email/{log.template}.txt", context)
    html = render_to_string(f"registrations/email/{log.template}.html", context)

    msg = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [log.to_email])
    msg.attach_alternative(html, "text/html")
    msg.mixed_subtype = "related"  # lets the HTML refer to the QR images by Content-ID
    for t in tickets:
        img = MIMEImage(qr_png(t["code"]), _subtype="png")
        img.add_header("Content-ID", f"<{t['cid']}>")
        img.add_header("Content-Disposition", "inline", filename=f"{t['code']}.png")
        msg.attach(img)
    return msg


def prepare_order_logs(order):
    """Create the EmailLog rows an order needs (idempotent). The order row is locked so that two
    workers racing on the same order cannot create duplicates."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        logs = []
        buyer = (order.buyer_email or "").lower()
        if buyer:
            log, _ = EmailLog.objects.get_or_create(
                order=order, registration=None, template=ORDER_CONFIRMATION, to_email=buyer
            )
            logs.append(log)
        if settings.EMAIL_TICKETS_TO_PARTICIPANTS:
            for reg in order.registrations.filter(status=Registration.Status.CONFIRMED).order_by("id"):
                if reg.email and reg.email != buyer:
                    log, _ = EmailLog.objects.get_or_create(
                        order=order, registration=reg, template=PARTICIPANT_TICKET, to_email=reg.email
                    )
                    logs.append(log)
        return logs


def deliver(log_id):
    """Send one EmailLog. Safe to call repeatedly: a sent log is never sent again, and a row lock
    (where the database supports it) stops two workers sending the same email at once."""
    with transaction.atomic():
        qs = EmailLog.objects.filter(pk=log_id).exclude(status=EmailLog.Status.SENT)
        if connection.features.has_select_for_update_skip_locked:
            qs = qs.select_for_update(skip_locked=True, of=("self",))
        log = qs.first()
        if log is None:
            return None
        log.attempts += 1
        log.last_attempt_at = timezone.now()
        try:
            build_message(log).send(fail_silently=False)
            log.status = EmailLog.Status.SENT
            log.sent_at = timezone.now()
            log.error = ""
        except Exception as exc:  # recorded and retried by the sweeper, up to MAX_EMAIL_ATTEMPTS
            logger.warning("Email %s failed (attempt %s): %s", log.pk, log.attempts, exc)
            log.status = EmailLog.Status.FAILED
            log.error = str(exc)[:500]
        log.save()
        return log
