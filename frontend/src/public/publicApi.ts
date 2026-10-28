import type { FormSchema, Section } from "@/form-renderer/schema";

export interface EventCardData {
  slug: string;
  name: string;
  starts_at: string;
  ends_at: string;
  timezone: string;
  location: string;
}

export interface PublicEvent extends EventCardData {
  cover_image_url: string | null;
  status: "open" | "sold_out" | "closed";
  max_tickets: number;
  form: { version: number; schema: FormSchema };
  turnstile_site_key: string | null;
}

export interface Confirmation {
  buyer_email: string;
  registrations: { ticket_code: string; name: string }[];
  event: EventCardData;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export interface RegisterResult { status: number; data: any }

const base = (slug: string) => `/api/v1/public/events/${encodeURIComponent(slug)}`;

/** null when the event does not exist or is not published. */
export async function fetchEvent(slug: string): Promise<PublicEvent | null> {
  const res = await fetch(`${base(slug)}/`, { headers: { Accept: "application/json" } });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function postRegistration(slug: string, body: unknown, idempotencyKey: string): Promise<RegisterResult> {
  const res = await fetch(`${base(slug)}/register/`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json", "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(body),
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { status: res.status, data };
}

export class UploadError extends Error {}

/** Uploads straight to S3 with a presigned POST and returns the object key to submit as the answer. */
export async function uploadFile(slug: string, section: Section, field: string, file: File): Promise<string> {
  const presign = await fetch(`${base(slug)}/upload-url/`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({
      section, field, filename: file.name, content_type: file.type || "application/octet-stream", size: file.size,
    }),
  });
  if (!presign.ok) {
    let detail = "Could not upload the file.";
    try {
      detail = (await presign.json()).detail ?? detail;
    } catch {
      /* keep the default message */
    }
    throw new UploadError(detail);
  }
  const { key, upload } = (await presign.json()) as { key: string; upload: { url: string; fields: Record<string, string> } };
  const form = new FormData();
  Object.entries(upload.fields).forEach(([k, v]) => form.append(k, v));
  form.append("file", file); // S3 requires the file to be the last field
  const res = await fetch(upload.url, { method: "POST", body: form });
  if (!res.ok) throw new UploadError("Could not upload the file. Please try again.");
  return key;
}
