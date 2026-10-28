from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from events.schema import MAX_FIELDS_PER_SECTION, clean_schema, default_schema, validate_schema


def with_field(**field):
    s = default_schema()
    base = {"key": "extra", "type": "text", "label": "Extra", "required": False}
    s["participant"].append({**base, **field})
    return s


class RuleTests(SimpleTestCase):
    def assertInvalid(self, schema):
        with self.assertRaises(ValidationError):
            validate_schema(schema)

    def test_typed_rules_accept_valid_values(self):
        validate_schema(with_field(validation={"min_length": 2, "max_length": 50}))
        validate_schema(with_field(type="number", validation={"min": 0, "max": 99.5}))
        validate_schema(with_field(type="date", validation={"min_date": "2026-01-01", "max_date": "2026-12-31"}))
        validate_schema(with_field(type="file", validation={"max_size_mb": 5, "allowed_extensions": ["pdf", "png"]}))

    def test_rejects_bad_rules(self):
        self.assertInvalid(with_field(validation={"pattern": "(a+)+$"}))  # regex is not supported
        self.assertInvalid(with_field(validation={"max_length": "10"}))
        self.assertInvalid(with_field(validation={"min_length": 10, "max_length": 5}))
        self.assertInvalid(with_field(type="number", validation={"min": True}))
        self.assertInvalid(with_field(type="date", validation={"min_date": "tomorrow"}))
        self.assertInvalid(with_field(type="file", validation={"allowed_extensions": ["../etc"]}))
        self.assertInvalid(with_field(type="country", validation={"max_length": 3}))

    def test_visible_if_must_point_to_an_earlier_field(self):
        s = default_schema()
        s["participant"].append(
            {"key": "diet", "type": "select", "label": "Diet", "options": [{"value": "veg", "label": "Veg"}]}
        )
        s["participant"].append(
            {"key": "notes", "type": "text", "label": "Notes", "visible_if": {"field": "diet", "equals": "veg"}}
        )
        validate_schema(s)
        s["participant"][-1]["visible_if"] = {"field": "later", "equals": "x"}
        self.assertInvalid(s)
        s["participant"][-1]["visible_if"] = {"field": "notes", "equals": "x"}  # itself
        self.assertInvalid(s)
        s["participant"][-1]["visible_if"] = {"field": "diet"}
        self.assertInvalid(s)

    def test_section_size_cap(self):
        s = default_schema()
        s["participant"] = [
            {"key": f"f{i}", "type": "text", "label": "F"} for i in range(MAX_FIELDS_PER_SECTION + 1)
        ]
        self.assertInvalid(s)


class CleanTests(SimpleTestCase):
    def test_strips_html_drops_unknown_keys_and_fills_defaults(self):
        s = with_field(label="<script>alert(1)</script>Company", evil="x", help_text="<i>hint</i>")
        cleaned = clean_schema(s)
        f = cleaned["participant"][-1]
        self.assertEqual(f["label"], "alert(1)Company")
        self.assertEqual(f["help_text"], "hint")
        self.assertNotIn("evil", f)
        self.assertEqual(f["system"], False)

    def test_label_that_is_only_markup_is_rejected(self):
        with self.assertRaises(ValidationError):
            clean_schema(with_field(label="<b></b>"))

    def test_default_schema_is_a_fixed_point(self):
        self.assertEqual(clean_schema(default_schema()), default_schema())
