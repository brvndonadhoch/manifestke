import { CalendarCheck, FileText, Pencil, Plus, Search, Users, CalendarDays } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import PageHeader from "@/components/PageHeader";
import Tabs from "@/components/Tabs";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Alert, Card, Spinner, StatusBadge } from "@/components/ui/misc";
import { ProgressBar, StatCard } from "@/components/ui/stat";
import { useDebounced } from "@/lib/hooks";
import { PAGE_SIZE, useEventCount, useEvents, useOrgs } from "@/lib/queries";
import { formatInZone } from "@/lib/tz";
import { cn } from "@/lib/utils";

type Status = "" | "published" | "draft";

export default function EventsPage() {
  const [params] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [status, setStatus] = useState<Status>("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q);
  // The top-bar search navigates here with ?q=, so keep the box in step with the address.
  useEffect(() => {
    setQ(params.get("q") ?? "");
    setPage(1);
  }, [params]);

  const { data, isLoading, isError, isFetching } = useEvents({ q: dq, status, page });
  const all = useEventCount("");
  const published = useEventCount("published");
  const draft = useEventCount("draft");
  const { data: orgs } = useOrgs();
  const canCreate = (orgs ?? []).some((o) => o.role !== "viewer");
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Events"
        subtitle="Create, publish and manage your events."
        actions={canCreate && (
          <Link to="/events/new" className={cn(buttonVariants())}>
            <Plus className="h-4 w-4" aria-hidden="true" /> Create event
          </Link>
        )}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard variant="border" tone="primary" label="Total events" value={all.data ?? "-"} icon={CalendarDays} />
        <StatCard variant="border" tone="success" label="Published" value={published.data ?? "-"} icon={CalendarCheck} />
        <StatCard variant="border" tone="warning" label="Draft" value={draft.data ?? "-"} icon={FileText} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs<Status>
          label="Filter by status"
          value={status}
          onChange={(v) => { setStatus(v); setPage(1); }}
          options={[
            { value: "", label: "All" },
            { value: "published", label: "Published" },
            { value: "draft", label: "Draft" },
          ]}
        />
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <Input aria-label="Search events" placeholder="Search by name" className="pl-9" value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
      </div>

      {isLoading && <Spinner label="Loading events" />}
      {isError && <Alert>Could not load events.</Alert>}
      {data && (
        <Card className={cn("overflow-x-auto", isFetching && "opacity-70")}>
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Your events</caption>
            <thead className="bg-muted/60 text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th scope="col" className="w-12 px-5 py-3 font-semibold">#</th>
                <th scope="col" className="px-3 py-3 font-semibold">Event</th>
                <th scope="col" className="px-3 py-3 font-semibold">Date and time</th>
                <th scope="col" className="px-3 py-3 font-semibold">Status</th>
                <th scope="col" className="px-3 py-3 font-semibold">Registered</th>
                <th scope="col" className="px-5 py-3 text-right font-semibold"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((ev, i) => (
                <tr key={ev.id} className="border-t hover:bg-muted/40">
                  <td className="px-5 py-3.5 text-muted-foreground">{(page - 1) * PAGE_SIZE + i + 1}</td>
                  <td className="px-3 py-3.5">
                    <Link to={`/events/${ev.id}/dashboard`} className="font-semibold hover:text-primary">{ev.name}</Link>
                    {ev.location && <div className="text-xs text-muted-foreground">{ev.location}</div>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3.5">{formatInZone(ev.starts_at, ev.timezone)}</td>
                  <td className="px-3 py-3.5"><StatusBadge status={ev.status} /></td>
                  <td className="min-w-[9rem] px-3 py-3.5">
                    <div className="mb-1 text-xs">{ev.registered_count} / {ev.capacity ?? "∞"}</div>
                    {ev.capacity ? <ProgressBar label={`${ev.name} capacity used`} value={(100 * ev.registered_count) / ev.capacity} /> : null}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-right">
                    <Link to={`/events/${ev.id}/participants`} aria-label={`Participants of ${ev.name}`}
                      className="mr-1 inline-flex rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground">
                      <Users className="h-4 w-4" aria-hidden="true" />
                    </Link>
                    <Link to={`/events/${ev.id}/data`} aria-label={`Edit ${ev.name}`}
                      className="inline-flex rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground">
                      <Pencil className="h-4 w-4" aria-hidden="true" />
                    </Link>
                  </td>
                </tr>
              ))}
              {data.results.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-muted-foreground">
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
    </div>
  );
}
