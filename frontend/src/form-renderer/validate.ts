import { COUNTRIES } from "./countries";
import type { FieldType, FormField, Value, Values } from "./schema";

export const DEFAULT_MAX_LENGTH: Partial<Record<FieldType, number>> = {
  text: 255, textarea: 5000, email: 254, phone: 30,
};
export const DEFAULT_MAX_FILE_MB = 10;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_RE = /^\+?[0-9 ()\-.]{6,30}$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/** Is the field shown, given the current answers? Hidden fields are never required or validated. */
export function isVisible(field: FormField, values: Values): boolean {
  const cond = field.visible_if;
  if (!cond) return true;
  const v = values[cond.field];
  if (typeof cond.equals === "boolean") return Boolean(v) === cond.equals;
  if (Array.isArray(v)) return v.map(String).includes(String(cond.equals));
  return String(v ?? "") === String(cond.equals);
}

export function isEmpty(field: FormField, value: Value): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === "string") return value.trim() === "";
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === "boolean") return field.type === "checkbox" ? value === false : false;
  return false;
}

/** Returns an error message, or null when the value is acceptable. The server applies the same rules. */
export function validateField(field: FormField, value: Value): string | null {
  if (isEmpty(field, value)) return field.required ? "This field is required." : null;
  const r = field.validation ?? {};

  switch (field.type) {
    case "text":
    case "textarea":
    case "email":
    case "phone": {
      const s = String(value).trim();
      const max = r.max_length ?? DEFAULT_MAX_LENGTH[field.type] ?? 255;
      if (s.length > max) return `Use at most ${max} characters.`;
      if (r.min_length !== undefined && s.length < r.min_length) return `Use at least ${r.min_length} characters.`;
      if (field.type === "email" && !EMAIL_RE.test(s)) return "Enter a valid email address.";
      if (field.type === "phone" && (!PHONE_RE.test(s) || s.replace(/\D/g, "").length < 6)) {
        return "Enter a valid phone number.";
      }
      return null;
    }
    case "number": {
      const n = Number(String(value).trim());
      if (!Number.isFinite(n)) return "Enter a number.";
      if (r.min !== undefined && n < r.min) return `Enter a number of at least ${r.min}.`;
      if (r.max !== undefined && n > r.max) return `Enter a number of at most ${r.max}.`;
      return null;
    }
    case "date": {
      const s = String(value);
      if (!DATE_RE.test(s) || Number.isNaN(Date.parse(`${s}T00:00:00Z`))) return "Enter a valid date.";
      if (r.min_date && s < r.min_date) return `Choose a date on or after ${r.min_date}.`;
      if (r.max_date && s > r.max_date) return `Choose a date on or before ${r.max_date}.`;
      return null;
    }
    case "select":
    case "radio":
      return field.options.some((o) => o.value === value) ? null : "Choose one of the options.";
    case "country":
      return COUNTRIES.includes(String(value)) ? null : "Choose a country.";
    case "checkbox":
      return null;
    case "multiselect": {
      const list = Array.isArray(value) ? value : [];
      if (!list.every((v) => field.options.some((o) => o.value === v))) return "Choose from the listed options.";
      if (r.min_selected !== undefined && list.length < r.min_selected) return `Choose at least ${r.min_selected}.`;
      if (r.max_selected !== undefined && list.length > r.max_selected) return `Choose at most ${r.max_selected}.`;
      return null;
    }
    case "file": {
      if (!(value instanceof File)) return "Choose a file.";
      const maxMb = r.max_size_mb ?? DEFAULT_MAX_FILE_MB;
      if (value.size > maxMb * 1024 * 1024) return `The file must be ${maxMb} MB or smaller.`;
      if (r.allowed_extensions?.length) {
        const ext = value.name.split(".").pop()?.toLowerCase() ?? "";
        if (!r.allowed_extensions.includes(ext)) return `Allowed file types: ${r.allowed_extensions.join(", ")}.`;
      }
      return null;
    }
  }
}

export function validateSection(fields: FormField[], values: Values): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const f of fields) {
    if (!isVisible(f, values)) continue;
    const msg = validateField(f, values[f.key]);
    if (msg) errors[f.key] = msg;
  }
  return errors;
}
