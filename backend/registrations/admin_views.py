import logging
import os
import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import IntegrityError, connection, transaction
from django.db.models import Count, F, Q
from django.db.models.functions import TruncDate
from django.http import FileResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from core.pagination import DefaultPagination
from events import storage
from events.models import Event
from events.public import invalidate_public_event
from organizations.models import Organization
from organizations.services import has_role, org_ids_for_user

from . import exports, privacy, validation
from .models import ExportJob, Registration
from .participants import filtered_registrations
from .services import holder_name
from .tasks import generate_export, send_ticket_email

logger = logging.getLogger(__name__)


class EventScoped(APIView):
    """Base for organizer endpoints nested under an event. Other organizations' events are 404."""

    def event_for(self, request, event_id, role="viewer"):
        event = Event.objects.for_user(request.user).select_related("organization").filter(pk=event_id).first()
        if event is None:
            raise NotFound("Event not found.")
        if not has_role(request.user, event.organization_id, role):
            raise PermissionDenied()
        return event

    def registration_for(self, event, pk):
        reg = (Registration.objects.select_related("order", "form_version").filter(pk=pk, event=event).first())
        if reg is None:
            raise NotFound("Participant not found.")
        return reg


def reg_row(r):
    return {
        "id": r.pk, "ticket_code": r.ticket_code, "status": r.status, "name": holder_name(r.answers),
        "email": r.email, "checked_in_at": r.checked_in_at, "created_at": r.created_at,
        "order_id": r.order_id, "buyer_email": r.order.buyer_email,
    }


def reg_detail(r):
    schema = r.form_version.schema
    return {
        **reg_row(r),
        "answers": r.answers,
        "buyer_answers": r.order.buyer_answers,
        "form_version": r.form_version.version,
        "schema": {"participant": schema["participant"], "buyer": schema["buyer"]},
        "order": {
            "id": r.order_id, "ticket_count": r.order.ticket_count, "created_at": r.order.created_at,
            "tickets": [
                {"id": s.pk, "ticket_code": s.ticket_code, "name": holder_name(s.answers), "status": s.status}
                for s in r.order.registrations.order_by("id")
            ],
        },
    }


# ---------------------------------------------------------------- participants
class ParticipantListView(EventScoped):
    def get(self, request, event_id):
        event = self.event_for(request, event_id)
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(filtered_registrations(event, request.query_params), request, view=self)
        return paginator.get_paginated_response([reg_row(r) for r in page])


class ParticipantDetailView(EventScoped):
    def get(self, request, event_id, pk):
        event = self.event_for(request, event_id)
        return Response(reg_detail(self.registration_for(event, pk)))

    def patch(self, request, event_id, pk):
        """Edit the participant's answers. Validated against the form version the person registered with."""
        event = self.event_for(request, event_id, "editor")
        reg = self.registration_for(event, pk)
        incoming = request.data.get("answers") if isinstance(request.data, dict) else None
        if not isinstance(incoming, dict):
            return Response({"code": "validation_error", "detail": "Send an 'answers' object."}, status=400)
        old = reg.answers
        cleaned, errors = validation.clean_answers(
            reg.form_version.schema["participant"], {**old, **incoming}, {"upload_prefix": f"uploads/{event.pk}/"}
        )
        if errors:
            return Response({"code": "validation_error", "errors": errors}, status=400)
        reg.answers = cleaned
        reg.email = cleaned.get("email", "") if isinstance(cleaned.get("email"), str) else ""
        try:
            with transaction.atomic():
                reg.save(update_fields=["answers", "email"])
        except IntegrityError:
            return Response(
                {"code": "duplicate_email", "errors": {"email": "This email is already registered for this event."}},
                status=status.HTTP_409_CONFLICT,
            )
        changed = sorted(k for k in set(old) | set(cleaned) if old.get(k) != cleaned.get(k))
        record("registration.update", request=request, organization=event.organization, obj=reg,
               changes={"fields": changed})  # field names only, never the values
        return Response(reg_detail(self.registration_for(event, pk)))


class ParticipantCancelView(EventScoped):
    def post(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        with transaction.atomic():
            qs = Registration.objects.filter(pk=pk, event=event)
            if connection.features.has_select_for_update_of:
                qs = qs.select_for_update(of=("self",))  # two organizers cancelling at once must not double-decrement
            reg = qs.first()
            if reg is None:
                raise NotFound("Participant not found.")
            if reg.status != Registration.Status.CANCELLED:
                reg.status = Registration.Status.CANCELLED
                reg.checked_in_at = None
                reg.save(update_fields=["status", "checked_in_at"])
                # Frees the place (and, via the partial unique index, the email address).
                Event.objects.filter(pk=event.pk, registered_count__gt=0).update(registered_count=F("registered_count") - 1)
                order = reg.order
                if not order.registrations.filter(status=Registration.Status.CONFIRMED).exists():
                    order.status = order.Status.CANCELLED
                    order.save(update_fields=["status"])
                record("registration.cancel", request=request, organization=event.organization, obj=reg)
        invalidate_public_event(event.slug)
        return Response(reg_detail(self.registration_for(event, pk)))


class ParticipantCheckInView(EventScoped):
    def post(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        reg = self.registration_for(event, pk)
        checked_in = request.data.get("checked_in", True) if isinstance(request.data, dict) else True
        if not isinstance(checked_in, bool):
            return Response({"detail": "'checked_in' must be true or false."}, status=400)
        if reg.status != Registration.Status.CONFIRMED:
            return Response({"detail": "A cancelled registration cannot be checked in."}, status=409)
        if checked_in != (reg.checked_in_at is not None):
            reg.checked_in_at = timezone.now() if checked_in else None
            reg.save(update_fields=["checked_in_at"])
            record("registration.check_in" if checked_in else "registration.undo_check_in", request=request,
                   organization=event.organization, obj=reg)
        return Response(reg_detail(self.registration_for(event, pk)))


class ParticipantResendView(EventScoped):
    def post(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        reg = self.registration_for(event, pk)
        if reg.status != Registration.Status.CONFIRMED:
            return Response({"detail": "A cancelled registration has no active ticket to send."}, status=409)
        to = reg.email or reg.order.buyer_email
        if not to:
            return Response({"detail": "This registration has no email address."}, status=400)
        try:
            send_ticket_email.delay(reg.pk, to)
        except Exception:
            logger.exception("Could not queue ticket email for registration %s", reg.pk)
            return Response({"detail": "The email service is unavailable. Please try again shortly."}, status=503)
        record("registration.resend", request=request, organization=event.organization, obj=reg)
        return Response({"queued": True, "to": to}, status=status.HTTP_202_ACCEPTED)


class ParticipantFileView(EventScoped):
    """Short-lived signed link to a file an attendee uploaded. Editors only: it is personal data."""

    def get(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        reg = self.registration_for(event, pk)
        section = request.query_params.get("section", "participant")
        field_key = request.query_params.get("field", "")
        if section not in ("participant", "buyer"):
            return Response({"detail": "Unknown section."}, status=400)
        if not any(f["key"] == field_key and f["type"] == "file" for f in reg.form_version.schema[section]):
            raise NotFound("No such file field.")
        answers = reg.answers if section == "participant" else reg.order.buyer_answers
        key = answers.get(field_key)
        if not isinstance(key, str) or not key.startswith(f"uploads/{event.pk}/"):
            raise NotFound("No file uploaded.")
        if not storage.is_configured():
            return Response({"detail": "File storage is not configured."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        filename = re.sub(r"[^A-Za-z0-9._-]", "_", key.rsplit("/", 1)[-1])[:100] or "file"
        record("registration.download_file", request=request, organization=event.organization, obj=reg,
               changes={"field": field_key})
        return Response({"url": storage.presign_download(key, filename, expires=120)})


# ---------------------------------------------------------------- overview (home dashboard)
class OverviewView(APIView):
    """Totals across every organization the user belongs to. Never includes anyone else's events."""

    def get(self, request):
        try:
            tz = ZoneInfo(request.query_params.get("tz") or "UTC")
        except (ZoneInfoNotFoundError, ValueError, OSError):  # OSError: a directory name such as "America"
            tz = ZoneInfo("UTC")
        now = timezone.now()
        events = Event.objects.for_user(request.user)
        counts = events.aggregate(
            total=Count("id"),
            published=Count("id", filter=Q(status=Event.Status.PUBLISHED)),
            draft=Count("id", filter=Q(status=Event.Status.DRAFT)),
            upcoming=Count("id", filter=Q(status=Event.Status.PUBLISHED, ends_at__gt=now)),
        )
        regs = Registration.objects.filter(event__in=events, status=Registration.Status.CONFIRMED)

        start = now.astimezone(tz).date() - timedelta(days=29)
        per_day = {
            row["day"]: row["n"]
            for row in regs.filter(created_at__gte=datetime.combine(start, time.min, tzinfo=tz))
            .annotate(day=TruncDate("created_at", tzinfo=tz)).values("day").annotate(n=Count("id"))
        }
        series = [
            {"date": (start + timedelta(days=i)).isoformat(), "count": per_day.get(start + timedelta(days=i), 0)}
            for i in range(30)
        ]

        def card(e):
            return {
                "id": e.pk, "name": e.name, "starts_at": e.starts_at, "ends_at": e.ends_at, "timezone": e.timezone,
                "location": e.location, "cover_image_url": storage.cover_url(e.cover_image_key),
                "registered_count": e.registered_count, "capacity": e.capacity,
            }

        upcoming = events.filter(status=Event.Status.PUBLISHED, ends_at__gt=now).order_by("starts_at", "id")[:5]
        popular = events.filter(registered_count__gt=0).order_by("-registered_count", "name")[:5]
        return Response({
            "events": counts,
            "registrations": {
                "total": regs.count(),
                "checked_in": regs.filter(checked_in_at__isnull=False).count(),
                "last_30_days": sum(p["count"] for p in series),
                "per_day": series,
            },
            "upcoming": [card(e) for e in upcoming],
            "popular": [
                {"id": e.pk, "name": e.name, "registered_count": e.registered_count, "capacity": e.capacity} for e in popular
            ],
            "timezone": str(tz),
        })


# ---------------------------------------------------------------- dashboard
class DashboardView(EventScoped):
    def get(self, request, event_id):
        event = self.event_for(request, event_id)
        regs = Registration.objects.filter(event=event)
        confirmed = regs.filter(status=Registration.Status.CONFIRMED)
        total = confirmed.count()

        tz = ZoneInfo(event.timezone)
        per_day = {
            row["day"]: row["n"]
            for row in confirmed.annotate(day=TruncDate("created_at", tzinfo=tz)).values("day").annotate(n=Count("id"))
        }
        series = []
        if per_day:
            last = max(max(per_day), timezone.now().astimezone(tz).date())
            day = max(min(per_day), last - timedelta(days=365))
            while day <= last:
                series.append({"date": day.isoformat(), "count": per_day.get(day, 0)})
                day += timedelta(days=1)

        return Response({
            "registrations": total,
            "cancelled": regs.filter(status=Registration.Status.CANCELLED).count(),
            "checked_in": confirmed.filter(checked_in_at__isnull=False).count(),
            "orders": event.orders.filter(status="confirmed").count(),
            "capacity": event.capacity,
            "capacity_used": None if not event.capacity else round(100 * event.registered_count / event.capacity, 1),
            "remaining": None if event.capacity is None else max(0, event.capacity - event.registered_count),
            "timezone": event.timezone,
            "per_day": series,
        })


# ---------------------------------------------------------------- exports
def job_payload(job):
    return {
        "id": job.pk, "format": job.format, "status": job.status, "row_count": job.row_count,
        "error": job.error, "created_at": job.created_at, "finished_at": job.finished_at,
        "available": job.status == ExportJob.Status.DONE and bool(job.file_key),
    }


class ExportListCreateView(EventScoped):
    """Exports contain personal data, so they need the editor role (viewers can look, not download)."""

    def get(self, request, event_id):
        event = self.event_for(request, event_id, "editor")
        return Response([job_payload(j) for j in event.exports.order_by("-created_at")[:10]])

    def post(self, request, event_id):
        event = self.event_for(request, event_id, "editor")
        data = request.data if isinstance(request.data, dict) else {}
        fmt = data.get("format")
        if fmt not in ExportJob.Format.values:
            return Response({"detail": "Choose csv or xlsx."}, status=400)
        busy = event.exports.filter(
            status__in=[ExportJob.Status.QUEUED, ExportJob.Status.RUNNING],
            created_at__gt=timezone.now() - timedelta(minutes=15),
        ).exists()
        if busy:
            return Response({"detail": "An export is already being prepared. Wait for it to finish."}, status=409)
        filters = {k: str(data.get(k) or "")[:100] for k in ("q", "status", "checked_in")}
        job = ExportJob.objects.create(event=event, requested_by=request.user, format=fmt, filters=filters)
        record("export.create", request=request, organization=event.organization, obj=job, changes={"format": fmt})
        try:
            generate_export.delay(job.pk)
        except Exception:
            logger.exception("Could not queue export %s", job.pk)
            job.status, job.error, job.finished_at = ExportJob.Status.FAILED, "The background worker is not available.", timezone.now()
            job.save(update_fields=["status", "error", "finished_at"])
        job.refresh_from_db()
        return Response(job_payload(job), status=status.HTTP_202_ACCEPTED)


class ExportJobView(EventScoped):
    def job_for(self, event, pk):
        job = event.exports.filter(pk=pk).first()
        if job is None:
            raise NotFound("Export not found.")
        return job


class ExportDetailView(ExportJobView):
    def get(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        return Response(job_payload(self.job_for(event, pk)))


class ExportDownloadView(ExportJobView):
    """Returns {url}: a short-lived signed S3 link, or (in development) this API's own file endpoint."""

    def get(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        job = self.job_for(event, pk)
        if job.status != ExportJob.Status.DONE:
            return Response({"detail": "The export is not ready yet."}, status=409)
        if not job.file_key:
            return Response({"detail": "This export has expired. Create a new one."}, status=status.HTTP_410_GONE)
        record("export.download", request=request, organization=event.organization, obj=job)
        if storage.is_configured():
            return Response({"url": storage.presign_download(job.file_key, exports.export_filename(job))})
        return Response({"url": f"/api/v1/events/{event.pk}/exports/{job.pk}/file/"})


class ExportFileView(ExportJobView):
    """Development fallback when no S3 bucket is configured."""

    def get(self, request, event_id, pk):
        event = self.event_for(request, event_id, "editor")
        job = self.job_for(event, pk)
        path = exports.local_path(job.file_key) if job.file_key else ""
        if storage.is_configured() or not path or not os.path.exists(path):
            raise NotFound("File not found.")
        return FileResponse(open(path, "rb"), as_attachment=True, filename=exports.export_filename(job))


# ---------------------------------------------------------------- privacy (GDPR)
class PrivacyView(APIView):
    """Export or erase everything held about one email address within an organization."""

    action = None  # "export" (editors) or "erase" (owners only)

    def post(self, request, org_id):
        if not org_ids_for_user(request.user).filter(pk=org_id).exists():
            raise NotFound("Organization not found.")
        role = "owner" if self.action == "erase" else "editor"
        if not has_role(request.user, org_id, role):
            raise PermissionDenied()
        data = request.data if isinstance(request.data, dict) else {}
        email = privacy.normalise(data.get("email"))
        event_id = data.get("event_id")
        if "@" not in email or (event_id is not None and (isinstance(event_id, bool) or not isinstance(event_id, int))):
            return Response({"detail": "Send a valid 'email' (and optionally an integer 'event_id')."}, status=400)
        org = Organization.objects.get(pk=org_id)
        if event_id is not None and not org.events.filter(pk=event_id).exists():
            raise NotFound("Event not found.")
        if self.action == "export":
            result = privacy.export_person(org, email, event_id)
            record("privacy.export", request=request, organization=org,
                   changes={"registrations": len(result["registrations"]), "orders": len(result["orders_as_buyer"])})
            return Response(result)
        if data.get("confirm") is not True:
            return Response({"detail": "Erasing is permanent. Send {\"confirm\": true} to proceed."}, status=400)
        counts = privacy.erase_person(org, email, event_id)
        record("privacy.erase", request=request, organization=org, changes=counts)  # counts only, never the address
        return Response(counts)


class PrivacyExportView(PrivacyView):
    action = "export"


class PrivacyEraseView(PrivacyView):
    action = "erase"
