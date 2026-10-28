import type { FormField, FormSchema, Values } from "@/form-renderer/schema";
import { isEmpty, isVisible, validateSection } from "@/form-renderer/validate";

type Errors = Record<string, string>;

/** The answers to send: visible fields only, strings trimmed, empty answers left out. */
export function buildAnswers(fields: FormField[], values: Values): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of fields) {
    if (!isVisible(f, values)) continue;
    const v = values[f.key];
    if (isEmpty(f, v)) {
      if (f.type === "checkbox") out[f.key] = false;
      continue;
    }
    out[f.key] = typeof v === "string" ? v.trim() : v;
  }
  return out;
}

export interface ClientErrors {
  participants: Errors[];
  buyer: Errors;
  count: number;
}

const str = (v: unknown) => (typeof v === "string" ? v.trim().toLowerCase() : "");

/** Same rules the server applies, so most mistakes are caught before anything is sent. */
export function validateAll(schema: FormSchema, participants: Values[], buyer: Values): ClientErrors {
  const pErrors = participants.map((v) => validateSection(schema.participant, v));
  const bErrors = validateSection(schema.buyer, buyer);

  const hasField = (fields: FormField[], key: string) => fields.some((f) => f.key === key && isVisible(f, buyer));
  if (
    hasField(schema.buyer, "email") && hasField(schema.buyer, "confirmation_email") &&
    !bErrors.confirmation_email && str(buyer.email) && str(buyer.confirmation_email) &&
    str(buyer.email) !== str(buyer.confirmation_email)
  ) {
    bErrors.confirmation_email = "The email addresses do not match.";
  }

  const seen = new Set<string>();
  participants.forEach((v, i) => {
    const addr = str(v.email);
    if (!addr || pErrors[i].email) return;
    if (seen.has(addr)) pErrors[i].email = "This email is already used by another participant in this order.";
    seen.add(addr);
  });

  const count = pErrors.reduce((n, e) => n + Object.keys(e).length, 0) + Object.keys(bErrors).length;
  return { participants: pErrors, buyer: bErrors, count };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function mapServerErrors(data: any, participantCount: number) {
  const participants: Errors[] = Array.from({ length: participantCount }, (_, i) => ({ ...(data?.participants?.[i] ?? {}) }));
  const buyer: Errors = { ...(data?.buyer ?? {}) };
  const top: string | null = typeof data?.detail === "string" ? data.detail : null;
  return { participants, buyer, top };
}

/** Sent as Idempotency-Key. Reused for retries of the same submission, so a retry can never double-register. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID().replace(/-/g, "");
}
