import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { EventItem, Org, Page, User } from "@/types";
import type { Overview } from "@/types/participants";
import { ApiError, get } from "./api";

export const PAGE_SIZE = 25;

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    staleTime: 60_000,
    retry: false,
    queryFn: async (): Promise<User | null> => {
      try {
        return await get<User>("/auth/me/");
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
  });
}

export function useOrgs() {
  return useQuery({ queryKey: ["orgs"], queryFn: () => get<Org[]>("/organizations/"), staleTime: 5 * 60_000 });
}

export interface EventParams {
  q: string;
  status: string;
  page: number;
}

export function useEvents(p: EventParams) {
  const qs = new URLSearchParams();
  if (p.q) qs.set("q", p.q);
  if (p.status) qs.set("status", p.status);
  qs.set("page", String(p.page));
  return useQuery({
    queryKey: ["events", p],
    queryFn: () => get<Page<EventItem>>(`/events/?${qs}`),
    placeholderData: keepPreviousData,
  });
}

export function useEvent(id: number) {
  return useQuery({ queryKey: ["event", id], queryFn: () => get<EventItem>(`/events/${id}/`), retry: false });
}

/** For the sidebar: only fetches when the URL is inside an event. Shares its cache entry with useEvent. */
export function useEventOptional(id: number | null) {
  return useQuery({
    queryKey: ["event", id],
    queryFn: () => get<EventItem>(`/events/${id}/`),
    enabled: id !== null,
    retry: false,
  });
}

/** Number of events with a status ("" = all), from a one-row page. Cached under "events" so edits refresh it. */
export function useEventCount(status: "" | "published" | "draft") {
  return useQuery({
    queryKey: ["events", "count", status],
    queryFn: async () => (await get<Page<EventItem>>(`/events/?page_size=1${status ? `&status=${status}` : ""}`)).count,
  });
}

export function useOverview(tz: string) {
  return useQuery({
    queryKey: ["overview", tz],
    queryFn: () => get<Overview>(`/overview/?tz=${encodeURIComponent(tz)}`),
    refetchInterval: 60_000,
  });
}
