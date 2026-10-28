import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { EventItem, Org, Page, User } from "@/types";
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
