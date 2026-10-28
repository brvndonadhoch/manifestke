from django.test import SimpleTestCase

from registrations.export_format import build_columns, format_answer, safe_cell


def f(key, label, ftype="text", options=None):
    return {"key": key, "label": label, "type": ftype, "options": options or []}


class SafeCellTests(SimpleTestCase):
    def test_formula_prefixes_are_neutralised(self):
        for bad in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"):
            self.assertEqual(safe_cell(bad), "'" + bad)
        self.assertEqual(safe_cell("hello"), "hello")
        self.assertEqual(safe_cell(-5), -5)
        self.assertEqual(safe_cell(""), "")


class BuildColumnsTests(SimpleTestCase):
    def test_newest_version_wins_and_old_only_fields_are_kept(self):
        newest = [f("name", "Full name"), f("city", "City")]
        older = [f("name", "Name"), f("email", "Email", "email")]
        cols = build_columns([newest, older])
        self.assertEqual([(c["key"], c["label"]) for c in cols], [("name", "Full name"), ("city", "City"), ("email", "Email")])


class FormatAnswerTests(SimpleTestCase):
    opts = [{"value": "veg", "label": "Vegetarian"}, {"value": "other", "label": "Other"}]

    def test_values(self):
        sel = f("diet", "Diet", "select", self.opts)
        self.assertEqual(format_answer(sel, "veg"), "Vegetarian")
        self.assertEqual(format_answer(sel, "gone"), "gone")  # an option removed later still exports
        multi = f("m", "M", "multiselect", self.opts)
        self.assertEqual(format_answer(multi, ["veg", "other"]), "Vegetarian; Other")
        self.assertEqual(format_answer(f("c", "C", "checkbox"), True), "Yes")
        self.assertEqual(format_answer(f("c", "C", "checkbox"), False), "No")
        self.assertEqual(format_answer(f("cv", "CV", "file"), "uploads/7/abc/cv.pdf"), "cv.pdf")
        self.assertEqual(format_answer(f("n", "N", "number"), 5), 5)
        self.assertEqual(format_answer(f("t", "T"), None), "")
