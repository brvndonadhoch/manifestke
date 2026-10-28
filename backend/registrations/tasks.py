import logging
import os
import tempfile
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from events import storage

from .models import EmailLog, ExportJob, Order

logger = logging.getLogger(__name__)

CONTENT_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@shared_task
def send_order_confirmation(order_id):
    """Email the buyer all tickets, and each participant with their own address their own ticket."""
    from . import emails  # imported lazily: emails -> services -> tasks

    order = Order.objects.filter(pk=order_id).first()
    if order is None or order.status != Order.Status.CONFIRMED:
        return
    for log in emails.prepare_order_logs(order):
        emails.deliver(log.pk)


@shared_task
def deliver_email_log(log_id):
    from . import emails

    emails.deliver(log_id)


@shared_task
def send_ticket_email(registration_id, to_email):
    """Organizer-requested resend of one ticket. Always creates a fresh log, so it can be repeated."""
    from . import emails
    from .models import Registration

    reg = Registration.objects.select_related("order").filter(pk=registration_id).first()
    if reg is None:
        return
    log = EmailLog.objects.create(
        order=reg.order, registration=reg, template=emails.PARTICIPANT_TICKET, to_email=to_email
    )
    emails.deliver(log.pk)


@shared_task
def sweep_unsent_emails():
    """Safety net, run by Celery beat: queues confirmations that never got queued (broker was down) and
    retries failed ones with exponential backoff (5, 10, 20, 40 minutes), at most MAX_EMAIL_ATTEMPTS times."""
    now = timezone.now()
    recent = now - timedelta(hours=24)

    orders = (
        Order.objects.filter(status=Order.Status.CONFIRMED, created_at__gt=recent,
                             created_at__lt=now - timedelta(minutes=2), email_logs__isnull=True)
        .exclude(buyer_email="")[:200]
    )
    for order in orders:
        send_order_confirmation.delay(order.pk)

    pending = EmailLog.objects.filter(
        status__in=[EmailLog.Status.QUEUED, EmailLog.Status.FAILED],
        attempts__lt=settings.MAX_EMAIL_ATTEMPTS, created_at__gt=recent,
    )[:200]
    for log in pending:
        wait = timedelta(minutes=2) if log.attempts == 0 else timedelta(minutes=5 * 2 ** (log.attempts - 1))
        if now - (log.last_attempt_at or log.created_at) >= wait:
            deliver_email_log.delay(log.pk)


@shared_task
def generate_export(job_id):
    from . import exports

    job = ExportJob.objects.select_related("event").filter(pk=job_id).first()
    if job is None or job.status not in (ExportJob.Status.QUEUED, ExportJob.Status.RUNNING):
        return
    job.status = ExportJob.Status.RUNNING
    job.save(update_fields=["status"])
    fd, tmp = tempfile.mkstemp(suffix=f".{job.format}")
    os.close(fd)
    try:
        count = exports.write_export(job, tmp)
        key = f"exports/{job.event_id}/{job.pk}.{job.format}"
        if storage.is_configured():
            storage.upload_file(key, tmp, CONTENT_TYPES[job.format])
        else:
            dest = exports.local_path(key)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(tmp, dest)
        job.file_key, job.row_count, job.status = key, count, ExportJob.Status.DONE
    except Exception as exc:
        logger.exception("Export %s failed", job_id)
        job.status, job.error = ExportJob.Status.FAILED, f"{type(exc).__name__}: {exc}"[:300]
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "file_key", "row_count", "error", "finished_at"])


@shared_task
def purge_old_exports():
    """Delete export files after EXPORT_TTL_DAYS (also set an S3 lifecycle rule on exports/ as a backstop)."""
    from . import exports

    cutoff = timezone.now() - timedelta(days=settings.EXPORT_TTL_DAYS)
    for job in ExportJob.objects.filter(created_at__lt=cutoff).exclude(file_key=""):
        try:
            if storage.is_configured():
                storage.delete_key(job.file_key)
            else:
                path = exports.local_path(job.file_key)
                if os.path.exists(path):
                    os.remove(path)
        except Exception:
            logger.warning("Could not delete export file %s", job.file_key, exc_info=True)
            continue
        job.file_key = ""
        job.save(update_fields=["file_key"])
