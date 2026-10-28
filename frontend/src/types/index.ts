export type Role = "owner" | "editor" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  otp_enabled: boolean;
}
export interface Org {
  id: number;
  name: string;
  role: Role;
}

export interface EventItem {
  id: number;
  organization: number;
  name: string;
  slug: string;
  status: "draft" | "published";
  starts_at: string;
  ends_at: string;
  timezone: string;
  location: string;
  cover_image_key: string;
  cover_image_url: string | null;
  capacity: number | null;
  registered_count: number;
  max_tickets_per_order: number;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
