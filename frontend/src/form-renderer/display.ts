import { countryName } from "./countries";
import type { FormField } from "./schema";

/** Human-readable form of a stored answer: option labels, country names, Yes/No, file names. */
export function displayValue(field: FormField, value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  const label = (v: string) => field.options.find((o) => o.value === v)?.label ?? v;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map((v) => label(String(v))).join(", ");
  if (field.type === "select" || field.type === "radio") return label(String(value));
  if (field.type === "country") return countryName(String(value));
  if (field.type === "file") return String(value).split("/").pop() ?? "";
  return String(value);
}
