"""Pure helpers for building export files (no Django imports, so they are easy to test)."""

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Spreadsheet formula injection guard: a text cell that starts with = + - @ is shown literally."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def build_columns(schemas):
    """Columns for one section across form versions.

    `schemas` is a list of that section's field lists, newest version first. Order and labels come from the
    newest version; fields that only exist in older versions are appended, so no answer is ever dropped."""
    columns, seen = [], set()
    for fields in schemas:
        for f in fields:
            if f["key"] in seen:
                continue
            seen.add(f["key"])
            columns.append({"key": f["key"], "label": f["label"], "type": f["type"], "options": f.get("options") or []})
    return columns


def _option_label(col, value):
    for o in col["options"]:
        if o["value"] == value:
            return o["label"]
    return str(value)


def format_answer(col, value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list):
        return "; ".join(_option_label(col, v) for v in value)
    if col["type"] in ("select", "radio"):
        return _option_label(col, value)
    if col["type"] == "file" and isinstance(value, str):
        return value.rsplit("/", 1)[-1]
    return value
