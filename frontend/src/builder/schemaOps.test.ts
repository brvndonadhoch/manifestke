import { describe, expect, it } from "vitest";
import type { FormSchema } from "@/form-renderer/schema";
import { addField, makeField, moveField, removeField, sanitizeConditions, updateField } from "./schemaOps";

const base = (): FormSchema => ({
  format: 1,
  participant: [
    { ...makeField("select"), key: "diet", label: "Diet" },
    { ...makeField("text"), key: "notes", label: "Notes", visible_if: { field: "diet", equals: "option-1" } },
    { ...makeField("text"), key: "other", label: "Other" },
  ],
  buyer: [],
});

describe("makeField / addField", () => {
  it("creates valid keys and default options", () => {
    const keys = new Set<string>();
    for (const t of ["text", "textarea", "email", "phone", "number", "date", "select", "radio", "checkbox", "multiselect", "country", "file"] as const) {
      const f = makeField(t);
      expect(f.key).toMatch(/^[a-z0-9_-]{1,64}$/);
      keys.add(f.key);
      expect(f.options.length > 0).toBe(["select", "radio", "multiselect"].includes(t));
    }
    expect(keys.size).toBe(12);
  });
  it("appends to the right section and returns the key", () => {
    const r = addField(base(), "buyer", "phone");
    expect(r.schema.buyer).toHaveLength(1);
    expect(r.schema.buyer[0].key).toBe(r.key);
    expect(r.schema.participant).toHaveLength(3);
  });
});

describe("updateField", () => {
  it("keeps the key when the label changes", () => {
    const s = updateField(base(), "participant", "diet", { label: "Dietary needs" });
    expect(s.participant[0].key).toBe("diet");
    expect(s.participant[0].label).toBe("Dietary needs");
  });
});

describe("conditions stay valid", () => {
  it("removing a field clears conditions that depended on it", () => {
    const r = removeField(base(), "participant", "diet");
    expect(r.cleared).toEqual(["Notes"]);
    expect(r.schema.participant.map((f) => f.key)).toEqual(["notes", "other"]);
    expect(r.schema.participant[0].visible_if).toBeNull();
  });
  it("moving a dependency below its dependent clears the condition", () => {
    const r = moveField(base(), "participant", 0, 2);
    expect(r.cleared).toEqual(["Notes"]);
    expect(r.schema.participant.map((f) => f.key)).toEqual(["notes", "other", "diet"]);
  });
  it("moving unrelated fields keeps conditions", () => {
    const r = moveField(base(), "participant", 2, 1);
    expect(r.cleared).toEqual([]);
    expect(r.schema.participant[2].visible_if).not.toBeNull();
  });
  it("sanitizeConditions leaves valid conditions alone", () => {
    expect(sanitizeConditions(base().participant).cleared).toEqual([]);
  });
});
