import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Copy, ExternalLink, MapPin } from "lucide-react";
import { useState } from "react";
import { Link, Outlet, useNavigate, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Alert, Card, Spinner, StatusBadge } from "@/components/ui/misc";
import { del, formError, post } from "@/lib/api";
import { useEvent, useOrgs } from "@/lib/queries";
import { formatInZone } from "@/lib/tz";
import type { EventItem } from "@/types";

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
      qc.invalidateQueries({ queryKey: ["overview"] });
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
      qc.invalidateQueries({ queryKey: ["overview"] });
      navigate("/events", { replace: true });
    },
    onError: (e) => setActionError(formError(e) ?? "Could not delete the event."),
  });

  if (isLoading) return <Spinner label="Loading event" />;
  if (isError || !event) {
    return (
      <Card className="mx-auto max-w-lg p-8 text-center">
        <p className="font-medium">Event not found.</p>
        <Link to="/events" className="text-primary hover:underline">Back to events</Link>
      </Card>
    );
  }

  const miniSite = `${window.location.origin}/e/${event.slug}`;
  const published = event.status === "published";
  const busy = lifecycle.isPending || duplicate.isPending || remove.isPending;

  return (
    <div className="space-y-5">
      <Card className="flex flex-wrap items-start justify-between gap-4 p-5">
        <div className="flex min-w-0 items-start gap-4">
          {event.cover_image_url ? (
            <img src={event.cover_image_url} alt="" className="h-16 w-16 shrink-0 rounded-xl object-cover" />
          ) : (
            <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <CalendarDays className="h-7 w-7" aria-hidden="true" />
            </span>
          )}
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="break-words text-2xl font-bold tracking-tight">{event.name}</h1>
              <StatusBadge status={event.status} />
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {formatInZone(event.starts_at, event.timezone)} to {formatInZone(event.ends_at, event.timezone)} ({event.timezone})
            </p>
            {event.location && (
              <p className="mt-0.5 flex items-center gap-1.5 text-sm text-muted-foreground">
                <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" /> {event.location}
              </p>
            )}
            <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">
              <span className="truncate text-muted-foreground" title={miniSite}>/e/{event.slug}</span>
              <button type="button" className="inline-flex items-center gap-1 text-primary hover:underline"
                onClick={() => navigator.clipboard.writeText(miniSite).then(() => {
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                })}>
                <Copy className="h-3 w-3" aria-hidden="true" /> {copied ? "Copied" : "Copy link"}
              </button>
              {published && (
                <a href={miniSite} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                  <ExternalLink className="h-3 w-3" aria-hidden="true" /> Open page
                </a>
              )}
            </div>
          </div>
        </div>

        {canEdit && (
          <div className="flex flex-wrap gap-2">
            <Button variant={published ? "outline" : "default"} disabled={busy}
              onClick={() => lifecycle.mutate(published ? "unpublish" : "publish")}>
              {published ? "Unpublish" : "Publish"}
            </Button>
            <Button variant="outline" disabled={busy} onClick={() => duplicate.mutate()}>Duplicate</Button>
            {canDelete && (
              <Button variant="ghost" className="text-destructive hover:bg-destructive/10" disabled={busy}
                onClick={() => {
                  if (window.confirm(`Delete “${event.name}”? This cannot be undone.`)) remove.mutate();
                }}>
                Delete
              </Button>
            )}
          </div>
        )}
      </Card>

      {actionError && <Alert>{actionError}</Alert>}
      <Outlet context={{ event, canEdit, canDelete }} />
    </div>
  );
}
