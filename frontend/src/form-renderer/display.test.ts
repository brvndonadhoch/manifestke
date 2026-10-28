import { describe, expect, it } from "vitest";
import { displayValue } from "./display";
import type { FormField } from "./schema";

const f = (o: Partial<FormField>): FormField => ({
  key: "k", type: "text", label: "K", placeholder: "", help_text: "", required: false, system: false,
  options: [{ value: "veg", label: "Vegetarian" }, { value: "oth", label: "Other" }], validation: {}, visible_if: null, ...o,
});

describe("displayValue", () => {
  it("shows labels instead of stored values", () => {
    expect(displayValue(f({ type: "select" }), "veg")).toBe("Vegetarian");
    expect(displayValue(f({ type: "multiselect" }), ["veg", "oth"])).toBe("Vegetarian, Other");
    expect(displayValue(f({ type: "select" }), "removed-option")).toBe("removed-option");
    expect(displayValue(f({ type: "checkbox" }), true)).toBe("Yes");
    expect(displayValue(f({ type: "country" }), "KE")).toBe("Kenya");
    expect(displayValue(f({ type: "file" }), "uploads/7/abc/cv.pdf")).toBe("cv.pdf");
    expect(displayValue(f({ type: "number" }), 5)).toBe("5");
    expect(displayValue(f({}), null)).toBe("");
  });
});
