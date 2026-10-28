import { describe, expect, it } from "vitest";
import { COUNTRIES } from "./countries";
import type { FormField } from "./schema";
import { isVisible, validateField, validateSection } from "./validate";

const field = (o: Partial<FormField> = {}): FormField => ({
  key: "f", type: "text", label: "F", placeholder: "", help_text: "", required: false, system: false,
  options: [], validation: {}, visible_if: null, ...o,
});
const choice = (type: "select" | "radio" | "multiselect", o: Partial<FormField> = {}) =>
  field({ type, options: [{ value: "a", label: "A" }, { value: "b", label: "B" }], ...o });

describe("validateField", () => {
  it("handles required and empty values", () => {
    expect(validateField(field({ required: true }), "  ")).toBe("This field is required.");
    expect(validateField(field({ required: true }), "x")).toBeNull();
    expect(validateField(field(), "")).toBeNull();
    expect(validateField(field({ type: "checkbox", required: true }), false)).toBe("This field is required.");
    expect(validateField(field({ type: "checkbox", required: true }), true)).toBeNull();
    expect(validateField(field({ type: "multiselect", required: true, options: [{ value: "a", label: "A" }] }), [])).toBe(
      "This field is required.",
    );
  });

  it("validates text length rules and defaults", () => {
    const f = field({ validation: { min_length: 3, max_length: 5 } });
    expect(validateField(f, "ab")).toBe("Use at least 3 characters.");
    expect(validateField(f, "abcdef")).toBe("Use at most 5 characters.");
    expect(validateField(f, "abcd")).toBeNull();
    expect(validateField(field(), "x".repeat(256))).toBe("Use at most 255 characters.");
  });

  it("validates email and phone", () => {
    expect(validateField(field({ type: "email" }), "nope")).toBe("Enter a valid email address.");
    expect(validateField(field({ type: "email" }), "a@b.co")).toBeNull();
    expect(validateField(field({ type: "phone" }), "abc")).toBe("Enter a valid phone number.");
    expect(validateField(field({ type: "phone" }), "+254 712 345 678")).toBeNull();
  });

  it("validates numbers and dates", () => {
    const n = field({ type: "number", validation: { min: 1, max: 10 } });
    expect(validateField(n, "abc")).toBe("Enter a number.");
    expect(validateField(n, "0")).toBe("Enter a number of at least 1.");
    expect(validateField(n, "11")).toBe("Enter a number of at most 10.");
    expect(validateField(n, "5.5")).toBeNull();
    const d = field({ type: "date", validation: { min_date: "2026-01-01", max_date: "2026-12-31" } });
    expect(validateField(d, "2026-13-45")).toBe("Enter a valid date.");
    expect(validateField(d, "2025-12-31")).toBe("Choose a date on or after 2026-01-01.");
    expect(validateField(d, "2027-01-01")).toBe("Choose a date on or before 2026-12-31.");
    expect(validateField(d, "2026-06-15")).toBeNull();
  });

  it("validates choices, countries and multiselect counts", () => {
    expect(validateField(choice("select"), "z")).toBe("Choose one of the options.");
    expect(validateField(choice("radio"), "a")).toBeNull();
    expect(validateField(field({ type: "country" }), "KE")).toBeNull();
    expect(validateField(field({ type: "country" }), "XX")).toBe("Choose a country.");
    const m = choice("multiselect", { validation: { min_selected: 1, max_selected: 1 } });
    expect(validateField(m, ["a", "b"])).toBe("Choose at most 1.");
    expect(validateField(m, ["a"])).toBeNull();
    expect(validateField(m, ["z"])).toBe("Choose from the listed options.");
  });

  it("validates files", () => {
    const f = field({ type: "file", validation: { allowed_extensions: ["pdf"], max_size_mb: 1 } });
    expect(validateField(f, new File(["x"], "a.png"))).toBe("Allowed file types: pdf.");
    expect(validateField(f, new File(["x"], "a.PDF"))).toBeNull();
    expect(validateField(f, new File([new Uint8Array(2 * 1024 * 1024)], "a.pdf"))).toBe("The file must be 1 MB or smaller.");
  });
});

describe("conditional visibility", () => {
  const dependent = field({ key: "diet_notes", required: true, visible_if: { field: "diet", equals: "veg" } });
  it("shows a field only when the condition matches", () => {
    expect(isVisible(dependent, { diet: "veg" })).toBe(true);
    expect(isVisible(dependent, { diet: "none" })).toBe(false);
    expect(isVisible(dependent, {})).toBe(false);
    expect(isVisible(field({ visible_if: { field: "c", equals: true } }), { c: true })).toBe(true);
    expect(isVisible(field({ visible_if: { field: "c", equals: true } }), { c: false })).toBe(false);
    expect(isVisible(field({ visible_if: { field: "c", equals: false } }), {})).toBe(true);
    expect(isVisible(dependent, { diet: ["x", "veg"] })).toBe(true);
  });
  it("does not require or validate hidden fields", () => {
    expect(validateSection([dependent], { diet: "none" })).toEqual({});
    expect(validateSection([dependent], { diet: "veg" })).toEqual({ diet_notes: "This field is required." });
  });
});

describe("countries", () => {
  it("has 249 unique ISO codes", () => {
    expect(COUNTRIES).toHaveLength(249);
    expect(new Set(COUNTRIES).size).toBe(249);
  });
});
