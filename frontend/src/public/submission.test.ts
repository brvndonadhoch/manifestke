import { describe, expect, it } from "vitest";
import type { FormField, FormSchema } from "@/form-renderer/schema";
import { buildAnswers, mapServerErrors, newIdempotencyKey, validateAll } from "./submission";

const f = (o: Partial<FormField>): FormField => ({
  key: "k", type: "text", label: "K", placeholder: "", help_text: "", required: false, system: false,
  options: [], validation: {}, visible_if: null, ...o,
});
const schema: FormSchema = {
  format: 1,
  participant: [f({ key: "first_name", required: true }), f({ key: "email", type: "email" })],
  buyer: [
    f({ key: "email", type: "email", required: true }),
    f({ key: "confirmation_email", type: "email", required: true }),
    f({ key: "agree", type: "checkbox" }),
    f({ key: "notes", visible_if: { field: "agree", equals: true } }),
  ],
};

describe("buildAnswers", () => {
  it("trims, skips empty and hidden answers, and keeps unchecked boxes as false", () => {
    expect(buildAnswers(schema.buyer, { email: "  a@b.co ", confirmation_email: "a@b.co", notes: "hidden" })).toEqual({
      email: "a@b.co", confirmation_email: "a@b.co", agree: false,
    });
    expect(buildAnswers(schema.buyer, { agree: true, notes: " hi " })).toEqual({ agree: true, notes: "hi" });
  });
});

describe("validateAll", () => {
  const buyer = { email: "a@b.co", confirmation_email: "a@b.co" };
  it("accepts a valid submission", () => {
    expect(validateAll(schema, [{ first_name: "Ada" }], buyer).count).toBe(0);
  });
  it("reports required fields per participant", () => {
    const r = validateAll(schema, [{ first_name: "Ada" }, {}], buyer);
    expect(r.participants[0]).toEqual({});
    expect(r.participants[1]).toEqual({ first_name: "This field is required." });
    expect(r.count).toBe(1);
  });
  it("checks that the confirmation email matches", () => {
    const r = validateAll(schema, [{ first_name: "Ada" }], { email: "a@b.co", confirmation_email: "x@b.co" });
    expect(r.buyer.confirmation_email).toBe("The email addresses do not match.");
  });
  it("rejects the same email twice in one order, ignoring case", () => {
    const r = validateAll(schema, [{ first_name: "A", email: "x@y.co" }, { first_name: "B", email: "X@Y.co" }], buyer);
    expect(r.participants[1].email).toBe("This email is already used by another participant in this order.");
  });
});

describe("mapServerErrors", () => {
  it("aligns participant errors and tolerates missing parts", () => {
    const r = mapServerErrors({ participants: [{}, { email: "Taken." }], buyer: { email: "Bad." }, detail: "Oops" }, 3);
    expect(r.participants).toEqual([{}, { email: "Taken." }, {}]);
    expect(r.buyer).toEqual({ email: "Bad." });
    expect(r.top).toBe("Oops");
    expect(mapServerErrors(null, 1)).toEqual({ participants: [{}], buyer: {}, top: null });
  });
});

describe("newIdempotencyKey", () => {
  it("fits the server's key format", () => {
    expect(newIdempotencyKey()).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  });
});
