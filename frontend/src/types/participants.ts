import type { FormField } from "@/form-renderer/schema";

export interface ParticipantRow {
  id: number;
  ticket_code: string;
  status: "confirmed" | "cancelled";
  name: string;
  email: string;
  checked_in_at: string | null;
  created_at: string;
  order_id: number;
  buyer_email: string;
}

export interface ParticipantDetail extends ParticipantRow {
  answers: Record<string, unknown>;
  buyer_answers: Record<string, unknown>;
  form_version: number;
  schema: { participant: FormField[]; buyer: FormField[] };
  order: {
    id: number;
    ticket_count: number;
    created_at: string;
    tickets: { id: number; ticket_code: string; name: string; status: string }[];
  };
}

export interface ExportJob {
  id: number;
  format: "csv" | "xlsx";
  status: "queued" | "running" | "done" | "failed";
  row_count: number;
  error: string;
  created_at: string;
  finished_at: string | null;
  available: boolean;
}

export interface DashboardData {
  registrations: number;
  cancelled: number;
  checked_in: number;
  orders: number;
  capacity: number | null;
  capacity_used: number | null;
  remaining: number | null;
  timezone: string;
  per_day: { date: string; count: number }[];
}

export interface OverviewEvent {
  id: number;
  name: string;
  starts_at: string;
  ends_at: string;
  timezone: string;
  location: string;
  cover_image_url: string | null;
  registered_count: number;
  capacity: number | null;
}

export interface Overview {
  events: { total: number; published: number; draft: number; upcoming: number };
  registrations: { total: number; checked_in: number; last_30_days: number; per_day: { date: string; count: number }[] };
  upcoming: OverviewEvent[];
  popular: { id: number; name: string; registered_count: number; capacity: number | null }[];
  timezone: string;
}
