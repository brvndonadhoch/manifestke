from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from core.testing import make_event
from events.models import Event
from events.schema import default_schema, validate_schema
from organizations.models import Organization


class EventModelTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme")

    def test_create_event_builds_form_with_default_version(self):
        event = make_event(self.org)
        self.assertEqual(event.slug, "launch-night")
        self.assertEqual(event.form.current_version, 1)
        schema = event.form.versions.get(version=1).schema
        self.assertEqual([f["key"] for f in schema["participant"]], ["last_name", "first_name", "email"])
        self.assertEqual(
            [f["key"] for f in schema["buyer"]],
            ["last_name", "first_name", "email", "confirmation_email", "phone"],
        )

    def test_slug_is_made_unique(self):
        make_event(self.org)
        self.assertEqual(make_event(self.org).slug, "launch-night-2")

    def test_new_version_leaves_old_untouched_and_versions_are_immutable(self):
        event = make_event(self.org)
        schema = default_schema()
        schema["participant"].append(
            {"key": "company", "type": "text", "label": "Company", "required": False}
        )
        v2 = event.form.add_version(schema)
        self.assertEqual(v2.version, 2)
        self.assertEqual(event.form.current_version, 2)
        v1 = event.form.versions.get(version=1)
        self.assertEqual(len(v1.schema["participant"]), 3)
        v1.schema = schema
        with self.assertRaises(RuntimeError):
            v1.save()

    def test_capacity_cannot_be_oversold(self):
        event = make_event(self.org, capacity=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Event.objects.filter(pk=event.pk).update(registered_count=3)

    def test_end_must_be_after_start(self):
        now = timezone.now()
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_event(self.org, starts_at=now, ends_at=now - timedelta(hours=1))


class SchemaValidationTests(TestCase):
    def test_default_schema_is_valid(self):
        validate_schema(default_schema())

    def test_rejects_unknown_type_duplicate_keys_and_empty_choices(self):
        s = default_schema()
        s["participant"][0]["type"] = "hologram"
        with self.assertRaises(ValidationError):
            validate_schema(s)

        s = default_schema()
        s["participant"].append(dict(s["participant"][0]))
        with self.assertRaises(ValidationError):
            validate_schema(s)

        s = default_schema()
        s["participant"].append({"key": "diet", "type": "select", "label": "Diet", "options": []})
        with self.assertRaises(ValidationError):
            validate_schema(s)

        s = default_schema()
        s["participant"].append(
            {"key": "diet", "type": "select", "label": "Diet", "options": [{"value": "veg", "label": "Vegetarian"}]}
        )
        validate_schema(s)

    def test_same_key_may_exist_in_both_sections(self):
        validate_schema(default_schema())  # last_name appears in participant and buyer
