import zoneinfo

from rest_framework import serializers

from . import storage
from .models import Event
from .services import RESERVED_SLUGS


class EventSerializer(serializers.ModelSerializer):
    organization = serializers.IntegerField(source="organization_id", read_only=True)
    organization_id = serializers.IntegerField(write_only=True, required=False)
    cover_image_url = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id", "organization", "organization_id", "name", "slug", "status",
            "starts_at", "ends_at", "timezone", "location",
            "cover_image_key", "cover_image_url", "capacity", "registered_count",
            "max_tickets_per_order", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "status", "registered_count", "created_at", "updated_at"]
        extra_kwargs = {
            "slug": {"required": False},
            "cover_image_key": {"required": False},
            "max_tickets_per_order": {"min_value": 1, "max_value": 50},
        }

    def to_internal_value(self, data):
        # Normalise before field validators run, so uniqueness is checked on the lowercase slug.
        if hasattr(data, "get") and isinstance(data.get("slug"), str):
            data = data.copy()
            data["slug"] = data["slug"].strip().lower()
        return super().to_internal_value(data)

    def get_cover_image_url(self, obj):
        return storage.cover_url(obj.cover_image_key)

    def validate_slug(self, value):
        value = value.lower()
        if value in RESERVED_SLUGS:
            raise serializers.ValidationError("This URL is reserved.")
        if len(value) < 3:
            raise serializers.ValidationError("Use at least 3 characters.")
        return value

    def validate_timezone(self, value):
        try:
            zoneinfo.ZoneInfo(value)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
            raise serializers.ValidationError("Unknown time zone.")
        return value

    def validate_cover_image_key(self, value):
        if not value:
            return ""
        if self.instance is None:
            raise serializers.ValidationError("Create the event first, then upload a cover image.")
        if value != self.instance.cover_image_key and not value.startswith(storage.cover_prefix(self.instance)):
            raise serializers.ValidationError("Invalid cover image key.")
        return value

    def validate(self, attrs):
        inst = self.instance
        if inst is not None:
            attrs.pop("organization_id", None)  # an event never moves between organizations
        starts = attrs.get("starts_at", inst.starts_at if inst else None)
        ends = attrs.get("ends_at", inst.ends_at if inst else None)
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "The end must be after the start."})
        capacity = attrs.get("capacity")
        if inst and capacity is not None and capacity < inst.registered_count:
            raise serializers.ValidationError(
                {"capacity": f"Capacity cannot be below the {inst.registered_count} existing registrations."}
            )
        if inst and inst.status == Event.Status.PUBLISHED and attrs.get("slug", inst.slug) != inst.slug:
            raise serializers.ValidationError({"slug": "Unpublish the event before changing its URL."})
        return attrs


class FormSaveSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False)
    base_version = serializers.IntegerField(min_value=0)
    schema = serializers.JSONField()


class CoverUploadSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(choices=sorted(storage.ALLOWED_TYPES))
