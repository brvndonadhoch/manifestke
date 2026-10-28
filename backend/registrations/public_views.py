import re
import uuid

from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core import turnstile
from core.throttling import PublicReadThrottle, PublicUploadThrottle, RegisterThrottle
from core.utils import get_client_ip
from events import storage
from events.models import Event
from events.public import get_public_payload

from . import services
from .models import Registration

KEY_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")
CACHE_CONTROL = "public, max-age=15, s-maxage=60, stale-while-revalidate=120"


class PublicView(APIView):
    authentication_classes = []  # anonymous JSON API: no session, so no CSRF; abuse is handled by Turnstile + throttles
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]


class PublicEventView(PublicView):
    throttle_classes = [PublicReadThrottle]

    def get(self, request, slug):
        slug = slug.lower()
        payload = get_public_payload(slug)
        if payload is None:
            raise NotFound("Event not found.")
        response = Response(payload)
        response["Cache-Control"] = CACHE_CONTROL
        return response


class RegisterView(PublicView):
    throttle_classes = [RegisterThrottle]

    def post(self, request, slug):
        key = request.headers.get("Idempotency-Key", "")
        if not KEY_RE.fullmatch(key):
            return Response({"code": "invalid_idempotency_key", "detail": "Missing or invalid Idempotency-Key header."},
                            status=status.HTTP_400_BAD_REQUEST)
        data = request.data
        if not (isinstance(data, dict) and isinstance(data.get("participants"), list)
                and all(isinstance(p, dict) for p in data["participants"]) and isinstance(data.get("buyer"), dict)):
            return Response({"code": "validation_error", "detail": "Invalid request."}, status=status.HTTP_400_BAD_REQUEST)

        slug = slug.lower()
        event = Event.objects.select_related("form").filter(slug=slug).first()
        if event is None:
            raise NotFound("Event not found.")
        try:
            payload, created = services.register(
                event, data["participants"], data["buyer"], key,
                human_check=lambda: turnstile.verify(data.get("turnstile_token"), get_client_ip(request)),
            )
        except services.Rejected as exc:
            return Response(exc.body, status=exc.status)
        response = Response(payload, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
        response["Cache-Control"] = "no-store"
        return response


class UploadUrlView(PublicView):
    """Presigned POST so attendees upload files straight to S3 (never through Django)."""

    throttle_classes = [PublicUploadThrottle]

    def post(self, request, slug):
        data = request.data if isinstance(request.data, dict) else {}
        slug = slug.lower()
        payload = get_public_payload(slug)
        if payload is None or payload["status"] != "open":
            raise NotFound("Event not found.")
        if not storage.is_configured():
            return Response({"detail": "File uploads are not available."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        section, field_key = data.get("section"), data.get("field")
        fields = payload["form"]["schema"].get(section if section in ("participant", "buyer") else "", [])
        field = next((f for f in fields if f["key"] == field_key and f["type"] == "file"), None)
        filename, content_type, size = data.get("filename"), data.get("content_type"), data.get("size")
        if (field is None or not isinstance(filename, str) or not filename or not isinstance(content_type, str)
                or len(content_type) > 100 or isinstance(size, bool) or not isinstance(size, int) or size <= 0):
            return Response({"detail": "Invalid upload request."}, status=status.HTTP_400_BAD_REQUEST)
        rules = field.get("validation") or {}
        max_mb = rules.get("max_size_mb", 10)
        if size > max_mb * 1024 * 1024:
            return Response({"detail": f"The file must be {max_mb} MB or smaller."}, status=status.HTTP_400_BAD_REQUEST)
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if rules.get("allowed_extensions") and ext not in rules["allowed_extensions"]:
            return Response({"detail": f"Allowed file types: {', '.join(rules['allowed_extensions'])}."},
                            status=status.HTTP_400_BAD_REQUEST)
        event_id = Event.objects.filter(slug=slug).values_list("pk", flat=True).first()
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[-100:]
        key = f"uploads/{event_id}/{uuid.uuid4().hex}/{safe}"
        upload = storage.presign_upload(key, content_type, int(max_mb * 1024 * 1024))
        return Response({"key": key, "upload": upload})


class RegistrationLookupView(PublicView):
    """Ticket details for the confirmation page. The code is the credential (about 50 bits of randomness)."""

    throttle_classes = [PublicReadThrottle]

    def get(self, request, code):
        reg = Registration.objects.select_related("event").filter(ticket_code=code.upper()).first()
        if reg is None:
            raise NotFound("Ticket not found.")
        response = Response({
            "ticket_code": reg.ticket_code,
            "status": reg.status,
            "name": services.holder_name(reg.answers),
            "event": services.event_card(reg.event),
        })
        response["Cache-Control"] = "no-store"
        return response


class QrView(PublicView):
    """The ticket's QR code as a PNG, for the confirmation page. The code alone is the content."""

    throttle_classes = [PublicReadThrottle]

    def get(self, request, code):
        from .emails import qr_png  # lazy: keeps the QR library out of unrelated requests

        code = code.upper()
        if not re.fullmatch(r"[A-Z0-9]{10}", code) or not Registration.objects.filter(ticket_code=code).exists():
            raise NotFound("Ticket not found.")
        response = HttpResponse(qr_png(code, scale=8), content_type="image/png")
        response["Cache-Control"] = "public, max-age=86400, immutable"
        return response
