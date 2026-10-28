import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from audit.services import record
from core.pagination import DefaultPagination
from core.permissions import OrgObjectPermission
from organizations.models import Organization
from organizations.services import has_role, org_ids_for_user

from . import storage
from .models import Event, Form
from .public import invalidate_public_event
from .schema import clean_schema
from .serializers import CoverUploadSerializer, EventSerializer, FormSaveSerializer
from .services import RESERVED_SLUGS, create_event, duplicate_event, ensure_form

TRACKED = ("name", "slug", "starts_at", "ends_at", "timezone", "location", "cover_image_key",
           "capacity", "max_tickets_per_order")
ORDERING = {"starts_at", "-starts_at", "name", "-name", "created_at", "-created_at"}
SLUG_RE = re.compile(r"^[a-z0-9-]{3,80}$")


def _snapshot(event):
    out = {}
    for f in TRACKED:
        v = getattr(event, f)
        out[f] = v.isoformat() if hasattr(v, "isoformat") else v
    return out


def _form_payload(form):
    version = form.versions.select_related("created_by").get(version=form.current_version)
    return {
        "name": form.name,
        "current_version": form.current_version,
        "schema": version.schema,
        "updated_at": version.created_at,
        "updated_by": version.created_by.email if version.created_by else None,
    }


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    permission_classes = [IsAuthenticated, OrgObjectPermission]
    pagination_class = DefaultPagination
    throttle_scope = None  # set per action via @action(throttle_scope=...)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Event.objects.none()
        # Every organization the user belongs to is visible; roles are enforced per object
        # (so a viewer gets 403 on writes, and other organizations' events are 404).
        qs = Event.objects.for_user(self.request.user).select_related("organization")
        if self.action == "list":
            p = self.request.query_params
            if p.get("status") in Event.Status.values:
                qs = qs.filter(status=p["status"])
            if p.get("organization", "").isdigit():
                qs = qs.filter(organization_id=int(p["organization"]))
            if p.get("q"):
                qs = qs.filter(name__icontains=p["q"][:100])
            ordering = p.get("ordering", "-starts_at")
            qs = qs.order_by(ordering if ordering in ORDERING else "-starts_at", "-id")
        return qs

    # ---- CRUD
    def _resolve_org(self, user, org_id):
        if org_id is None:
            editor_orgs = list(org_ids_for_user(user, "editor"))
            if len(editor_orgs) != 1:
                raise ValidationError({"organization_id": ["This field is required."]})
            org_id = editor_orgs[0]
        if not has_role(user, org_id, "editor"):
            raise PermissionDenied("You cannot create events in this organization.")
        return Organization.objects.get(pk=org_id)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        org = self._resolve_org(request.user, data.pop("organization_id", None))
        data.pop("cover_image_key", None)
        try:
            event = create_event(org, request.user, **data)
        except IntegrityError:
            raise ValidationError({"slug": ["This URL is already taken."]})
        record("event.create", request=request, organization=org, obj=event,
               changes={"name": event.name, "slug": event.slug})
        return Response(self.get_serializer(event).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        before = _snapshot(serializer.instance)
        old_slug = serializer.instance.slug
        event = serializer.save()
        invalidate_public_event(old_slug, event.slug)
        after = _snapshot(event)
        diff = {k: [before[k], after[k]] for k in TRACKED if before[k] != after[k]}
        if diff:
            record("event.update", request=self.request, organization=event.organization, obj=event, changes=diff)

    def destroy(self, request, *args, **kwargs):
        event = self.get_object()
        if event.registrations.exists():
            return Response(
                {"detail": "This event has registrations and cannot be deleted. Unpublish it instead."},
                status=status.HTTP_409_CONFLICT,
            )
        record("event.delete", request=request, organization=event.organization, obj=event,
               changes={"name": event.name, "slug": event.slug})
        with transaction.atomic():
            # Orders protect their form version (PROTECT), so remove them before the form goes.
            event.orders.all().delete()
            event.delete()
        invalidate_public_event(event.slug)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ---- lifecycle
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        event = self.get_object()
        if event.status != Event.Status.PUBLISHED:
            if event.ends_at <= timezone.now():
                raise ValidationError({"detail": "An event that has already ended cannot be published."})
            event.status = Event.Status.PUBLISHED
            event.save(update_fields=["status", "updated_at"])
            invalidate_public_event(event.slug)
            record("event.publish", request=request, organization=event.organization, obj=event)
        return Response(self.get_serializer(event).data)

    @action(detail=True, methods=["post"])
    def unpublish(self, request, pk=None):
        event = self.get_object()
        if event.status != Event.Status.DRAFT:
            event.status = Event.Status.DRAFT
            event.save(update_fields=["status", "updated_at"])
            invalidate_public_event(event.slug)
            record("event.unpublish", request=request, organization=event.organization, obj=event)
        return Response(self.get_serializer(event).data)

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        event = self.get_object()
        name = request.data.get("name") if isinstance(request.data, dict) else None
        copy = duplicate_event(event, request.user, name=name if isinstance(name, str) and name.strip() else None)
        record("event.duplicate", request=request, organization=event.organization, obj=copy,
               changes={"source_id": event.pk})
        return Response(self.get_serializer(copy).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="slug-available")
    def slug_available(self, request):
        slug = slugify(request.query_params.get("slug", ""))
        exclude = request.query_params.get("exclude", "")
        if not SLUG_RE.match(slug):
            return Response({"slug": slug, "available": False, "reason": "invalid"})
        if slug in RESERVED_SLUGS:
            return Response({"slug": slug, "available": False, "reason": "reserved"})
        qs = Event.objects.filter(slug=slug)
        if exclude.isdigit():
            qs = qs.exclude(pk=int(exclude))
        taken = qs.exists()
        return Response({"slug": slug, "available": not taken, "reason": "taken" if taken else None})

    # ---- cover image
    @action(detail=True, methods=["post"], url_path="cover-upload-url", throttle_scope="uploads")
    def cover_upload_url(self, request, pk=None):
        event = self.get_object()
        if not storage.is_configured():
            return Response({"detail": "Image uploads are not configured."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        s = CoverUploadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(storage.presign_cover_upload(event, s.validated_data["content_type"]))

    # ---- form builder
    @action(detail=True, methods=["get", "put"], url_path="form")
    def form(self, request, pk=None):
        event = self.get_object()
        if request.method == "GET":
            return Response(_form_payload(ensure_form(event, request.user)))

        s = FormSaveSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            schema = clean_schema(d["schema"])
        except DjangoValidationError as exc:
            raise ValidationError({"schema": exc.messages})

        with transaction.atomic():
            form = Form.objects.select_for_update().get(pk=ensure_form(event, request.user).pk)
            if d["base_version"] != form.current_version:
                return Response(
                    {"detail": "The form was changed by someone else. Reload and try again.",
                     "current_version": form.current_version},
                    status=status.HTTP_409_CONFLICT,
                )
            if "name" in d and d["name"] != form.name:
                form.name = d["name"]
                form.save(update_fields=["name"])
            current = form.versions.get(version=form.current_version)
            if schema != current.schema:
                new_version = form.add_version(schema, request.user)
                form.refresh_from_db()
                invalidate_public_event(event.slug)
                record("form.save", request=request, organization=event.organization, obj=event,
                       changes={"version": new_version.version})
        return Response(_form_payload(form))

    @action(detail=True, methods=["get"], url_path="form/versions", url_name="form-versions")
    def form_versions(self, request, pk=None):
        event = self.get_object()
        rows = ensure_form(event, request.user).versions.select_related("created_by").order_by("-version")
        return Response([
            {"version": v.version, "created_at": v.created_at,
             "created_by": v.created_by.email if v.created_by else None}
            for v in rows
        ])

    @action(detail=True, methods=["get"], url_path=r"form/versions/(?P<version>[0-9]+)",
            url_name="form-version-detail")
    def form_version_detail(self, request, pk=None, version=None):
        event = self.get_object()
        v = ensure_form(event, request.user).versions.filter(version=int(version)).first()
        if v is None:
            raise NotFound("No such form version.")
        return Response({"version": v.version, "schema": v.schema, "created_at": v.created_at})
