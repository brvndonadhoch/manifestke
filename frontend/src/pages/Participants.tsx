import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Fragment, useState } from "react";
import { useOutletContext } from "react-router-dom";
import ExportButtons from "@/components/ExportButtons";
import ParticipantDetailPanel from "@/components/ParticipantDetailPanel";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Alert, Card, Spinner } from "@/components/ui/misc";
import { formError, get, post } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { PAGE_SIZE } from "@/lib/queries";
import { formatInZone } from "@/lib/tz";
import { cn } from "@/lib/utils";
import type { Page } from "@/types";
import type { ParticipantRow } from "@/types/participants";
import type { EventContext } from "./EventPages";

export default function ParticipantsPage() {
  const { event, canEdit } = useOutletContext<EventContext>();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [checkedIn, setCheckedIn] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dq = useDebounced(q);

  const filters = { q: dq, status, checked_in: checkedIn };
  const query = useQuery({
    queryKey: ["participants", event.id, filters, page],
    placeholderData: keepPreviousData,
    queryFn: () => {
      const qs = new URLSearchParams({ page: String(page) });
      Object.entries(filters).forEach(([k, v]) => v && qs.set(k, v));
      return get<Page<ParticipantRow>>(`/events/${event.id}/participants/?${qs}`);
    },
  });

  const checkIn = useMutation({
    mutationFn: (row: ParticipantRow) =>
      post(`/events/${event.id}/participants/${row.id}/check-in/`, { checked_in: !row.checked_in_at }),
    onMutate: () => setError(null),
    onSuccess: (_d, row) => {
      qc.invalidateQueries({ queryKey: ["participants", event.id] });
      qc.invalidateQueries({ queryKey: ["participant", event.id, row.id] });
      qc.invalidateQueries({ queryKey: ["dashboard", event.id] });
    },
    onError: (e) => setError(formError(e) ?? "Could not update check-in."),
  });

  const data = query.data;
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;
  const reset = (fn: () => void) => { fn(); setPage(1); setOpen(null); };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Participants</h1>
          {data && <p className="text-sm text-muted-foreground">{data.count} {data.count === 1 ? "match" : "matches"}</p>}
        </div>
        {canEdit && <ExportButtons eventId={event.id} filters={filters} />}
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <Input aria-label="Search participants" placeholder="Name, email or ticket code" className="pl-9" value={q}
            onChange={(e) => reset(() => setQ(e.target.value))} />
        </div>
        <Select aria-label="Filter by status" className="w-40" value={status} onChange={(e) => reset(() => setStatus(e.target.value))}>
          <option value="">All statuses</option>
          <option value="confirmed">Confirmed</option>
          <option value="cancelled">Cancelled</option>
        </Select>
        <Select aria-label="Filter by check-in" className="w-44" value={checkedIn} onChange={(e) => reset(() => setCheckedIn(e.target.value))}>
          <option value="">Any check-in state</option>
          <option value="yes">Checked in</option>
          <option value="no">Not checked in</option>
        </Select>
      </div>

      {error && <Alert>{error}</Alert>}
      {query.isLoading && <Spinner label="Loading participants" />}
      {query.isError && <Alert>Could not load participants.</Alert>}

      {data && (
        <Card className={cn("overflow-x-auto", query.isFetching && "opacity-70")}>
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Participants</caption>
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th scope="col" className="px-4 py-3">Name</th>
                <th scope="col" className="px-4 py-3">Email</th>
                <th scope="col" className="px-4 py-3">Ticket</th>
                <th scope="col" className="px-4 py-3">Status</th>
                <th scope="col" className="px-4 py-3">Check-in</th>
                <th scope="col" className="px-4 py-3">Registered</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((r) => (
                <Fragment key={r.id}>
                  <tr className="border-b hover:bg-muted/40">
                    <td className="px-4 py-2.5">
                      <button type="button" aria-expanded={open === r.id} className="font-medium text-primary hover:underline"
                        onClick={() => setOpen(open === r.id ? null : r.id)}>
                        {r.name || "(no name)"}
                      </button>
                    </td>
                    <td className="px-4 py-2.5">{r.email || <span className="text-muted-foreground">{r.buyer_email}</span>}</td>
                    <td className="px-4 py-2.5"><code className="font-mono text-xs">{r.ticket_code}</code></td>
                    <td className="px-4 py-2.5">
                      <span className={cn("text-xs font-semibold uppercase", r.status === "cancelled" && "text-destructive")}>{r.status}</span>
                    </td>
                    <td className="px-4 py-2.5">
                      {r.status !== "confirmed" ? <span className="text-muted-foreground">-</span> : (
                        <Button size="sm" variant={r.checked_in_at ? "ghost" : "outline"} disabled={!canEdit || checkIn.isPending}
                          aria-label={`${r.checked_in_at ? "Undo check-in for" : "Check in"} ${r.name || r.ticket_code}`}
                          onClick={() => checkIn.mutate(r)}>
                          {r.checked_in_at ? `In ${formatInZone(r.checked_in_at, event.timezone).split(", ").pop()}` : "Check in"}
                        </Button>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2.5">{formatInZone(r.created_at, event.timezone)}</td>
                  </tr>
                  {open === r.id && (
                    <tr className="border-b">
                      <td colSpan={6} className="p-0">
                        <ParticipantDetailPanel eventId={event.id} id={r.id} canEdit={canEdit} timezone={event.timezone} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
              {data.results.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                  {dq || status || checkedIn ? "No participants match your filters." : "No registrations yet."}
                </td></tr>
              )}
            </tbody>
          </table>
        </Card>
      )}

      {data && pages > 1 && (
        <nav aria-label="Pagination" className="flex items-center justify-between text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => { setPage(page - 1); setOpen(null); }}>Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => { setPage(page + 1); setOpen(null); }}>Next</Button>
        </nav>
      )}
    </div>
  );
}
