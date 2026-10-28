"""Form schema format (stored as JSON in FormVersion.schema).

{"format": 1,
 "participant": [field, ...],   # asked once per ticket
 "buyer": [field, ...]}         # asked once per order

field = {key, type, label, placeholder, help_text, required, system,
         options: [{value, label}], validation: {...}, visible_if: null | {field, equals}}

`key` is stable: answers are stored under it, so renaming a label never orphans data.
Regex rules are deliberately not supported (ReDoS risk); use the typed rules below.
"""
import re
from copy import deepcopy
from datetime import date

from django.core.exceptions import ValidationError
from django.utils.html import strip_tags

SCHEMA_FORMAT = 1
SECTIONS = ("participant", "buyer")
FIELD_TYPES = {
    "text", "textarea", "email", "phone", "number", "date",
    "select", "radio", "checkbox", "multiselect", "country", "file",
}
CHOICE_TYPES = {"select", "radio", "multiselect"}
KEY_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
EXT_RE = re.compile(r"^[a-z0-9]{1,8}$")
MAX_FIELDS_PER_SECTION = 60
MAX_OPTIONS = 200

FIELD_KEYS = ("key", "type", "label", "placeholder", "help_text", "required", "system",
              "options", "validation", "visible_if")

# Allowed validation rules per field type: rule -> kind
RULES = {
    "text": {"min_length": "int", "max_length": "int"},
    "textarea": {"min_length": "int", "max_length": "int"},
    "email": {"max_length": "int"},
    "phone": {"max_length": "int"},
    "number": {"min": "num", "max": "num"},
    "date": {"min_date": "date", "max_date": "date"},
    "multiselect": {"min_selected": "int", "max_selected": "int"},
    "file": {"max_size_mb": "size", "allowed_extensions": "exts"},
}
RANGE_PAIRS = (("min_length", "max_length"), ("min", "max"), ("min_date", "max_date"),
               ("min_selected", "max_selected"))


def _field(key, type_, label, required):
    return {
        "key": key, "type": type_, "label": label, "placeholder": "", "help_text": "",
        "required": required, "system": True, "options": [], "validation": {}, "visible_if": None,
    }


DEFAULT_SCHEMA = {
    "format": SCHEMA_FORMAT,
    "participant": [
        _field("last_name", "text", "Last name", True),
        _field("first_name", "text", "First name", True),
        _field("email", "email", "Email", False),
    ],
    "buyer": [
        _field("last_name", "text", "Last name", True),
        _field("first_name", "text", "First name", True),
        _field("email", "email", "Email", True),
        _field("confirmation_email", "email", "Confirmation email", True),
        _field("phone", "phone", "Phone number", False),
    ],
}


def default_schema():
    return deepcopy(DEFAULT_SCHEMA)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_rules(key, ftype, rules):
    if rules in (None, {}):
        return
    if not isinstance(rules, dict):
        raise ValidationError(f"Field '{key}': validation must be an object.")
    allowed = RULES.get(ftype, {})
    for name, value in rules.items():
        kind = allowed.get(name)
        if kind is None:
            raise ValidationError(f"Field '{key}': rule '{name}' is not supported for type '{ftype}'.")
        ok = False
        if kind == "int":
            ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10000
        elif kind == "num":
            ok = _is_num(value)
        elif kind == "date":
            try:
                ok = isinstance(value, str) and bool(date.fromisoformat(value))
            except ValueError:
                ok = False
        elif kind == "size":
            ok = _is_num(value) and 0 < value <= 25
        elif kind == "exts":
            ok = (isinstance(value, list) and 0 < len(value) <= 20
                  and all(isinstance(e, str) and EXT_RE.match(e) for e in value))
        if not ok:
            raise ValidationError(f"Field '{key}': invalid value for rule '{name}'.")
    for lo, hi in RANGE_PAIRS:
        if lo in rules and hi in rules and rules[lo] > rules[hi]:
            raise ValidationError(f"Field '{key}': '{lo}' cannot be greater than '{hi}'.")


def validate_schema(schema):
    """Structural validation of a form schema. Raises django ValidationError."""
    if not isinstance(schema, dict) or schema.get("format") != SCHEMA_FORMAT:
        raise ValidationError(f"Schema must be an object with format={SCHEMA_FORMAT}.")
    for section in SECTIONS:
        fields = schema.get(section)
        if not isinstance(fields, list):
            raise ValidationError(f"Section '{section}' must be a list.")
        if len(fields) > MAX_FIELDS_PER_SECTION:
            raise ValidationError(f"Section '{section}' has more than {MAX_FIELDS_PER_SECTION} fields.")
        earlier = set()
        for f in fields:
            if not isinstance(f, dict):
                raise ValidationError(f"Fields in '{section}' must be objects.")
            key = f.get("key")
            if not isinstance(key, str) or not KEY_RE.match(key):
                raise ValidationError(f"Invalid field key in '{section}': {key!r}.")
            if key in earlier:
                raise ValidationError(f"Duplicate field key '{key}' in '{section}'.")
            if f.get("type") not in FIELD_TYPES:
                raise ValidationError(f"Unknown field type for '{key}': {f.get('type')!r}.")
            label = f.get("label")
            if not isinstance(label, str) or not label.strip() or len(label) > 200:
                raise ValidationError(f"Field '{key}' needs a label of 1-200 characters.")
            for text_key, limit in (("placeholder", 300), ("help_text", 500)):
                v = f.get(text_key, "")
                if not isinstance(v, str) or len(v) > limit:
                    raise ValidationError(f"Field '{key}': '{text_key}' must be text up to {limit} characters.")
            if not isinstance(f.get("required", False), bool):
                raise ValidationError(f"Field '{key}': 'required' must be true or false.")
            if f["type"] in CHOICE_TYPES:
                options = f.get("options")
                if not isinstance(options, list) or not options or len(options) > MAX_OPTIONS:
                    raise ValidationError(f"Field '{key}' needs between 1 and {MAX_OPTIONS} options.")
                values = [o.get("value") if isinstance(o, dict) else None for o in options]
                if any(not isinstance(v, str) or not v or len(v) > 100 for v in values) or len(set(values)) != len(values):
                    raise ValidationError(f"Field '{key}' has invalid or duplicate option values.")
            _check_rules(key, f["type"], f.get("validation"))
            cond = f.get("visible_if")
            if cond is not None:
                if not isinstance(cond, dict) or set(cond) != {"field", "equals"}:
                    raise ValidationError(f"Field '{key}': visible_if must be null or {{field, equals}}.")
                if cond["field"] not in earlier:
                    raise ValidationError(
                        f"Field '{key}': visible_if must reference a field placed above it in '{section}'."
                    )
                if not (isinstance(cond["equals"], (str, bool)) or _is_num(cond["equals"])):
                    raise ValidationError(f"Field '{key}': visible_if 'equals' must be text, number or boolean.")
            earlier.add(key)


def clean_schema(schema):
    """Validate, strip HTML from user-facing text, drop unknown keys and fill defaults.

    The result is the canonical form that gets stored, so identical forms compare equal.
    """
    validate_schema(schema)
    cleaned = {"format": SCHEMA_FORMAT}
    for section in SECTIONS:
        out = []
        for f in schema[section]:
            n = {k: deepcopy(f[k]) for k in FIELD_KEYS if k in f}
            for k in ("label", "placeholder", "help_text"):
                if k in n:
                    n[k] = strip_tags(n[k]).strip()
            n.setdefault("placeholder", "")
            n.setdefault("help_text", "")
            n["required"] = bool(n.get("required", False))
            n["system"] = bool(n.get("system", False))
            n["options"] = [
                {"value": o["value"], "label": strip_tags(str(o.get("label") or o["value"])).strip()[:200]}
                for o in (n.get("options") or [])
            ]
            n["validation"] = n.get("validation") or {}
            n["visible_if"] = n.get("visible_if")
            out.append(n)
        cleaned[section] = out
    validate_schema(cleaned)  # text may have become empty after stripping tags
    return cleaned
