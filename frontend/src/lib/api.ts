export class ApiError extends Error {
  status: number;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: any;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  constructor(status: number, data: any) {
    super(typeof data?.detail === "string" ? data.detail : `Request failed (${status})`);
    this.status = status;
    this.data = data;
  }
}

function cookie(name: string): string | null {
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : null;
}

async function ensureCsrf() {
  if (!cookie("csrftoken")) await fetch("/api/v1/auth/csrf/", { credentials: "same-origin" });
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    await ensureCsrf();
    const token = cookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const get = <T>(path: string) => api<T>("GET", path);
export const post = <T>(path: string, body?: unknown) => api<T>("POST", path, body ?? {});
export const patch = <T>(path: string, body: unknown) => api<T>("PATCH", path, body);
export const put = <T>(path: string, body: unknown) => api<T>("PUT", path, body);
export const del = <T>(path: string) => api<T>("DELETE", path);

/** First message per field from a DRF validation error, e.g. {name: "This field is required."}. */
export function fieldErrors(err: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!(err instanceof ApiError) || typeof err.data !== "object" || err.data === null) return out;
  for (const [k, v] of Object.entries(err.data as Record<string, unknown>)) {
    if (Array.isArray(v) && v.length) out[k] = String(v[0]);
    else if (typeof v === "string") out[k] = v;
  }
  return out;
}

/** A message for errors that are not tied to a field (null when field errors cover it). */
export function formError(err: unknown): string | null {
  if (!err) return null;
  if (!(err instanceof ApiError)) return "Something went wrong. Check your connection and try again.";
  if (typeof err.data?.detail === "string") return err.data.detail;
  if (err.status >= 500) return "The server had a problem. Please try again.";
  if (err.status === 429) return "Too many attempts. Please wait a minute and try again.";
  return Object.keys(fieldErrors(err)).length ? null : err.message;
}
