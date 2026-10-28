import { Plus, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Alert, Card, Spinner, StatusBadge } from "@/components/ui/misc";
import { useDebounced } from "@/lib/hooks";
import { PAGE_SIZE, useEvents, useOrgs } from "@/lib/queries";
import { formatInZone } from "@/lib/tz";
import { cn } from "@/lib/utils";

export default function EventsPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q);
  const { data, isLoading, isError, isFetching } = useEvents({ q: dq, status, page });
  const { data: orgs } = useOrgs();
  const canCreate = (orgs ?? []).some((o) => o.role !== "viewer");
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <main className="mx-auto max-w-[1400px] space-y-4 p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Events</h1>
        {canCreate && (
          <Link to="/events/new" className={cn(buttonVariants())}>
            <Plus className="h-4 w-4" aria-hidden="true" /> New event
          </Link>
        )}
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <Input aria-label="Search events" placeholder="Search by name" className="pl-9" value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <Select aria-label="Filter by status" className="w-40" value={status}
          onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          <option value="draft">Draft</option>
          <option value="published">Published</option>
        </Select>
      </div>

      {isLoading && <Spinner label="Loading events" />}
      {isError && <Alert>Could not load events.</Alert>}
      {data && (
        <Card className={cn("overflow-x-auto", isFetching && "opacity-70")}>
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Your events</caption>
            <thead className="border-b bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                <th scope="col" className="px-4 py-3">Event</th>
                <th scope="col" className="px-4 py-3">Starts</th>
                <th scope="col" className="px-4 py-3">Status</th>
                <th scope="col" className="px-4 py-3">Registered</th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((ev) => (
                <tr key={ev.id} className="border-b last:border-0 hover:bg-muted/40">
                  <td className="px-4 py-3">
                    <Link to={`/events/${ev.id}`} className="font-medium text-primary hover:underline">{ev.name}</Link>
                    {ev.location && <div className="text-xs text-muted-foreground">{ev.location}</div>}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">{formatInZone(ev.starts_at, ev.timezone)}</td>
                  <td className="px-4 py-3"><StatusBadge status={ev.status} /></td>
                  <td className="px-4 py-3">{ev.registered_count} / {ev.capacity ?? "∞"}</td>
                </tr>
              ))}
              {data.results.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-10 text-center text-muted-foreground">
                    {dq || status ? "No events match your filters." : "No events yet. Create your first one."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>
      )}

      {data && pages > 1 && (
        <nav aria-label="Pagination" className="flex items-center justify-between text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </nav>
      )}
    </main>
  );
}
