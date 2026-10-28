"""Parity tests: the same cases as frontend/src/form-renderer/form.test.ts, with the same messages."""
from django.test import SimpleTestCase

from core.countries import COUNTRIES
from registrations.validation import MISSING, clean_answers, clean_field, is_visible


def field(**o):
    base = {"key": "f", "type": "text", "label": "F", "placeholder": "", "help_text": "", "required": False,
            "system": False, "options": [], "validation": {}, "visible_if": None}
    base.update(o)
    return base


def choice(ftype, **o):
    return field(type=ftype, options=[{"value": "a", "label": "A"}, {"value": "b", "label": "B"}], **o)


def err(f, value, ctx=None):
    return clean_field(f, value, ctx or {})[1]


def val(f, value, ctx=None):
    return clean_field(f, value, ctx or {})[0]


class FieldRuleTests(SimpleTestCase):
    def test_required_and_empty(self):
        self.assertEqual(err(field(required=True), "  "), "This field is required.")
        self.assertIsNone(err(field(required=True), "x"))
        self.assertIsNone(err(field(), ""))
        self.assertEqual(err(field(type="checkbox", required=True), False), "This field is required.")
        self.assertIsNone(err(field(type="checkbox", required=True), True))
        self.assertEqual(val(field(type="checkbox"), None), False)
        self.assertIs(val(field(), ""), MISSING)
        self.assertEqual(err(choice("multiselect", required=True), []), "This field is required.")

    def test_text_lengths(self):
        f = field(validation={"min_length": 3, "max_length": 5})
        self.assertEqual(err(f, "ab"), "Use at least 3 characters.")
        self.assertEqual(err(f, "abcdef"), "Use at most 5 characters.")
        self.assertIsNone(err(f, "abcd"))
        self.assertEqual(err(field(), "x" * 256), "Use at most 255 characters.")
        self.assertEqual(val(field(), "  hi  "), "hi")
        self.assertEqual(err(field(), 5), "Enter text.")

    def test_email_and_phone(self):
        self.assertEqual(err(field(type="email"), "nope"), "Enter a valid email address.")
        self.assertIsNone(err(field(type="email"), "a@b.co"))
        self.assertEqual(err(field(type="phone"), "abc"), "Enter a valid phone number.")
        self.assertIsNone(err(field(type="phone"), "+254 712 345 678"))

    def test_numbers(self):
        n = field(type="number", validation={"min": 1, "max": 10})
        self.assertEqual(err(n, "abc"), "Enter a number.")
        self.assertEqual(err(n, "0"), "Enter a number of at least 1.")
        self.assertEqual(err(n, "11"), "Enter a number of at most 10.")
        self.assertIsNone(err(n, "5.5"))
        self.assertEqual(val(n, "5"), 5)
        self.assertEqual(val(n, "5.5"), 5.5)
        self.assertEqual(err(field(type="number"), True), "Enter a number.")
        self.assertEqual(err(field(type="number"), "NaN"), "Enter a number.")
        self.assertEqual(err(field(type="number"), "1e99"), "Enter a number.")

    def test_dates(self):
        d = field(type="date", validation={"min_date": "2026-01-01", "max_date": "2026-12-31"})
        self.assertEqual(err(d, "2026-13-45"), "Enter a valid date.")
        self.assertEqual(err(d, "2025-12-31"), "Choose a date on or after 2026-01-01.")
        self.assertEqual(err(d, "2027-01-01"), "Choose a date on or before 2026-12-31.")
        self.assertIsNone(err(d, "2026-06-15"))

    def test_choices_countries_multiselect(self):
        self.assertEqual(err(choice("select"), "z"), "Choose one of the options.")
        self.assertIsNone(err(choice("radio"), "a"))
        self.assertIsNone(err(field(type="country"), "KE"))
        self.assertEqual(err(field(type="country"), "XX"), "Choose a country.")
        m = choice("multiselect", validation={"min_selected": 1, "max_selected": 1})
        self.assertEqual(err(m, ["a", "b"]), "Choose at most 1.")
        self.assertIsNone(err(m, ["a"]))
        self.assertEqual(err(m, ["z"]), "Choose from the listed options.")
        self.assertEqual(val(choice("multiselect"), ["a", "a", "b"]), ["a", "b"])

    def test_files(self):
        ctx = {"upload_prefix": "uploads/7/"}
        f = field(type="file", validation={"allowed_extensions": ["pdf"]})
        self.assertEqual(err(f, "uploads/8/x/a.pdf", ctx), "Upload the file again.")
        self.assertEqual(err(f, "uploads/7/../8/a.pdf", ctx), "Upload the file again.")
        self.assertEqual(err(f, "uploads/7/x/a.png", ctx), "Allowed file types: pdf.")
        self.assertIsNone(err(f, "uploads/7/x/a.PDF".replace("PDF", "pdf"), ctx))

    def test_country_list_size(self):
        self.assertEqual(len(COUNTRIES), 249)


class VisibilityTests(SimpleTestCase):
    dependent = field(key="diet_notes", required=True, visible_if={"field": "diet", "equals": "veg"})

    def test_visible_if(self):
        self.assertTrue(is_visible(self.dependent, {"diet": "veg"}))
        self.assertFalse(is_visible(self.dependent, {"diet": "none"}))
        self.assertFalse(is_visible(self.dependent, {}))
        self.assertTrue(is_visible(field(visible_if={"field": "c", "equals": True}), {"c": True}))
        self.assertFalse(is_visible(field(visible_if={"field": "c", "equals": True}), {"c": False}))
        self.assertTrue(is_visible(field(visible_if={"field": "c", "equals": False}), {}))
        self.assertTrue(is_visible(self.dependent, {"diet": ["x", "veg"]}))
        self.assertTrue(is_visible(field(visible_if={"field": "n", "equals": 5}), {"n": "5"}))

    def test_hidden_fields_are_neither_required_nor_stored(self):
        self.assertEqual(clean_answers([self.dependent], {"diet": "none", "diet_notes": "x"}), ({}, {}))
        _, errors = clean_answers([self.dependent], {"diet": "veg"})
        self.assertEqual(errors, {"diet_notes": "This field is required."})

    def test_unknown_keys_are_dropped(self):
        cleaned, errors = clean_answers([field(key="a")], {"a": "x", "evil": "y"})
        self.assertEqual((cleaned, errors), ({"a": "x"}, {}))

    def test_non_dict_answers(self):
        self.assertEqual(clean_answers([field()], "nope")[1], {"_": "Invalid answers."})
