import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ExternalLink, Home, ListChecks, Settings, Users } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Alert, Spinner, StatusBadge } from "@/components/ui/misc";
import { del, formError, post } from "@/lib/api";
import { useEvent, useOrgs } from "@/lib/queries";
import { formatInZone } from "@/lib/tz";
import { cn } from "@/lib/utils";
import type { EventItem } from "@/types";

const link = ({ isActive }: { isActive: boolean }) =>
  cn("flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-primary/5",
    isActive && "bg-primary/10 font-semibold text-primary");

function Soon({ children }: { children: string }) {
  return (
    <li aria-disabled="true" className="flex items-center justify-between px-3 py-2 text-sm text-muted-foreground">
      {children}
      <span className="text-[10px] uppercase tracking-wide">Soon</span>
    </li>
  );
}

export default function EventLayout() {
  const { id } = useParams();
  const eventId = Number(id);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: event, isLoading, isError } = useEvent(eventId);
  const { data: orgs } = useOrgs();
  const [actionError, setActionError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const role = orgs?.find((o) => o.id === event?.organization)?.role;
  const canEdit = role === "owner" || role === "editor";
  const canDelete = role === "owner";

  const lifecycle = useMutation({
    mutationFn: (action: "publish" | "unpublish") => post<EventItem>(`/events/${eventId}/${action}/`),
    onMutate: () => setActionError(null),
    onSuccess: (ev) => {
      qc.setQueryData(["event", eventId], ev);
      qc.invalidateQueries({ queryKey: ["events"] });
    },
    onError: (e) => setActionError(formError(e) ?? "Could not change the status."),
  });
  const duplicate = useMutation({
    mutationFn: () => post<EventItem>(`/events/${eventId}/duplicate/`, {}),
    onMutate: () => setActionError(null),
    onSuccess: (copy) => {
      qc.invalidateQueries({ queryKey: ["events"] });
      navigate(`/events/${copy.id}/data`);
    },
    onError: (e) => setActionError(formError(e) ?? "Could not duplicate the event."),
  });
  const remove = useMutation({
    mutationFn: () => del(`/events/${eventId}/`),
    onMutate: () => setActionError(null),
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["event", eventId] });
      qc.invalidateQueries({ queryKey: ["events"] });
      navigate("/events", { replace: true });
    },
    onError: (e) => setActionError(formError(e) ?? "Could not delete the event."),
  });

  if (isLoading) return <Spinner label="Loading event" />;
  if (isError || !event) {
    return (
      <main className="mx-auto max-w-lg p-8 text-center">
        <p className="font-medium">Event not found.</p>
        <Link to="/events" className="text-primary hover:underline">Back to events</Link>
      </main>
    );
  }

  const miniSite = `${window.location.origin}/e/${event.slug}`;
  const published = event.status === "published";
  const busy = lifecycle.isPending || duplicate.isPending || remove.isPending;

  return (
    <div className="mx-auto flex max-w-[1400px] flex-col lg:flex-row">
      <aside className="w-full shrink-0 border-r bg-sidebar p-4 lg:min-h-[calc(100vh-3.5rem)] lg:w-72">
        <div className="space-y-2 border-b pb-4">
          <Link to="/events" className="text-xs text-primary hover:underline">← All events</Link>
          <h1 className="break-words text-lg font-bold">{event.name}</h1>
          <StatusBadge status={event.status} />
          <p className="text-xs text-muted-foreground">
            {formatInZone(event.starts_at, event.timezone)} – {formatInZone(event.ends_at, event.timezone)}
            <br />{event.timezone}
          </p>
          <div className="flex items-center gap-2 text-xs">
            <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate" title={miniSite}>/e/{event.slug}</span>
            <button type="button" className="text-primary hover:underline"
              onClick={() => navigator.clipboard.writeText(miniSite).then(() => {
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              })}>
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          {canEdit && (
            <div className="flex flex-wrap gap-2 pt-1">
              <Button size="sm" variant={published ? "outline" : "default"} disabled={busy}
                onClick={() => lifecycle.mutate(published ? "unpublish" : "publish")}>
                {published ? "Unpublish" : "Publish"}
              </Button>
              <Button size="sm" variant="outline" disabled={busy} onClick={() => duplicate.mutate()}>Duplicate</Button>
              {canDelete && (
                <Button size="sm" variant="ghost" className="text-destructive" disabled={busy}
                  onClick={() => {
                    if (window.confirm(`Delete “${event.name}”? This cannot be undone.`)) remove.mutate();
                  }}>
                  Delete
                </Button>
              )}
            </div>
          )}
          {actionError && <Alert>{actionError}</Alert>}
        </div>

        <nav aria-label="Event" className="pt-3">
          <ul className="space-y-0.5">
            <li><NavLink to="dashboard" className={link}><Home className="h-4 w-4" aria-hidden="true" />Dashboard</NavLink></li>
            <li>
              <div className="flex items-center gap-2 px-3 py-2 text-sm font-semibold">
                <Settings className="h-4 w-4" aria-hidden="true" />Configure
                <ChevronDown className="ml-auto h-4 w-4" aria-hidden="true" />
              </div>
              <ul className="ml-4 space-y-0.5 border-l pl-2">
                <li><NavLink to="data" className={link}>Event data</NavLink></li>
                <Soon>Pricing and sales launch</Soon>
                <Soon>Ticket visuals</Soon>
                <li><NavLink to="forms" className={link}><ListChecks className="h-4 w-4" aria-hidden="true" />Forms</NavLink></li>
              </ul>
            </li>
            <li><NavLink to="participants" className={link}><Users className="h-4 w-4" aria-hidden="true" />Participants</NavLink></li>
            <Soon>Communicate</Soon>
            <Soon>Sell</Soon>
            <Soon>Ticketing options</Soon>
          </ul>
        </nav>
      </aside>

      <main className="min-w-0 flex-1 p-4 sm:p-6">
        <Outlet context={{ event, canEdit, canDelete }} />
      </main>
    </div>
  );
}
