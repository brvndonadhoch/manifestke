"""Server-side answer validation. Mirrors frontend/src/form-renderer/validate.ts rule for rule,
with the same messages, so the browser and the server never disagree about what is valid."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from core.countries import COUNTRIES

MISSING = object()  # "no value": the answer is left out of the stored answers

DEFAULT_MAX_LENGTH = {"text": 255, "textarea": 5000, "email": 254, "phone": 30}
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PHONE_RE = re.compile(r"\+?[0-9 ()\-.]{6,30}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_KEY_LENGTH = 300


def _s(x):
    """String form matching JavaScript's String(): true/false, and 5.0 -> "5"."""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def is_visible(field, values):
    cond = field.get("visible_if")
    if not cond:
        return True
    v = values.get(cond["field"])
    eq = cond["equals"]
    if isinstance(eq, bool):
        return bool(v) == eq
    if isinstance(v, list):
        return _s(eq) in [_s(x) for x in v]
    return _s("" if v is None else v) == _s(eq)


def _is_empty(field, value):
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, list):
        return len(value) == 0
    if isinstance(value, bool):
        return field["type"] == "checkbox" and value is False
    return False


def clean_field(field, value, ctx):
    """Returns (cleaned_value, error). cleaned_value is MISSING when nothing should be stored."""
    ftype = field["type"]
    if _is_empty(field, value):
        if field.get("required"):
            return MISSING, "This field is required."
        return (False, None) if ftype == "checkbox" else (MISSING, None)
    r = field.get("validation") or {}

    if ftype in ("text", "textarea", "email", "phone"):
        if not isinstance(value, str):
            return MISSING, "Enter text."
        s = value.strip()
        mx = r.get("max_length", DEFAULT_MAX_LENGTH[ftype])
        if len(s) > mx:
            return MISSING, f"Use at most {_s(mx)} characters."
        if r.get("min_length") is not None and len(s) < r["min_length"]:
            return MISSING, f"Use at least {_s(r['min_length'])} characters."
        if ftype == "email" and not EMAIL_RE.fullmatch(s):
            return MISSING, "Enter a valid email address."
        if ftype == "phone" and (not PHONE_RE.fullmatch(s) or len(re.sub(r"\D", "", s)) < 6):
            return MISSING, "Enter a valid phone number."
        return s, None

    if ftype == "number":
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            return MISSING, "Enter a number."
        try:
            d = Decimal(str(value).strip())
        except InvalidOperation:
            return MISSING, "Enter a number."
        if not d.is_finite() or abs(d) > Decimal("1e15"):
            return MISSING, "Enter a number."
        if r.get("min") is not None and d < Decimal(str(r["min"])):
            return MISSING, f"Enter a number of at least {_s(r['min'])}."
        if r.get("max") is not None and d > Decimal(str(r["max"])):
            return MISSING, f"Enter a number of at most {_s(r['max'])}."
        return (int(d) if d == d.to_integral_value() else float(d)), None

    if ftype == "date":
        s = value if isinstance(value, str) else ""
        try:
            if not DATE_RE.fullmatch(s):
                raise ValueError
            date.fromisoformat(s)
        except ValueError:
            return MISSING, "Enter a valid date."
        if r.get("min_date") and s < r["min_date"]:
            return MISSING, f"Choose a date on or after {r['min_date']}."
        if r.get("max_date") and s > r["max_date"]:
            return MISSING, f"Choose a date on or before {r['max_date']}."
        return s, None

    if ftype in ("select", "radio"):
        if isinstance(value, str) and any(o["value"] == value for o in field.get("options", [])):
            return value, None
        return MISSING, "Choose one of the options."

    if ftype == "country":
        if isinstance(value, str) and value in COUNTRIES:
            return value, None
        return MISSING, "Choose a country."

    if ftype == "checkbox":
        if not isinstance(value, bool):
            return MISSING, "Invalid value."
        return value, None

    if ftype == "multiselect":
        allowed = {o["value"] for o in field.get("options", [])}
        if not isinstance(value, list) or not all(isinstance(v, str) and v in allowed for v in value):
            return MISSING, "Choose from the listed options."
        picked = list(dict.fromkeys(value))
        if r.get("min_selected") is not None and len(picked) < r["min_selected"]:
            return MISSING, f"Choose at least {_s(r['min_selected'])}."
        if r.get("max_selected") is not None and len(picked) > r["max_selected"]:
            return MISSING, f"Choose at most {_s(r['max_selected'])}."
        return picked, None

    if ftype == "file":
        # The browser uploads straight to S3 and sends the object key; we only check its shape here.
        prefix = ctx.get("upload_prefix", "uploads/")
        if not isinstance(value, str) or not value.startswith(prefix) or ".." in value or len(value) > MAX_KEY_LENGTH:
            return MISSING, "Upload the file again."
        exts = r.get("allowed_extensions")
        if exts and value.rsplit(".", 1)[-1].lower() not in exts:
            return MISSING, f"Allowed file types: {', '.join(exts)}."
        return value, None

    return MISSING, "Unsupported field."


def clean_answers(fields, raw, ctx=None):
    """Validate one set of answers. Returns (cleaned, errors) keyed by field key.
    Unknown keys and answers to hidden fields are dropped."""
    if not isinstance(raw, dict):
        return {}, {"_": "Invalid answers."}
    cleaned, errors = {}, {}
    for f in fields:
        if not is_visible(f, raw):
            continue
        value, err = clean_field(f, raw.get(f["key"]), ctx or {})
        if err:
            errors[f["key"]] = err
        elif value is not MISSING:
            cleaned[f["key"]] = value
    return cleaned, errors
