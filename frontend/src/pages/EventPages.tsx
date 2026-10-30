import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import CoverUpload from "@/components/CoverUpload";
import EventForm from "@/components/EventForm";
import PageHeader from "@/components/PageHeader";
import { Alert } from "@/components/ui/misc";
import { patch, post } from "@/lib/api";
import { useOrgs } from "@/lib/queries";
import type { EventItem } from "@/types";

export interface EventContext {
  event: EventItem;
  canEdit: boolean;
  canDelete: boolean;
}

export function EventCreatePage() {
  const { data: orgs } = useOrgs();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const editable = (orgs ?? []).filter((o) => o.role !== "viewer");

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <PageHeader title="New event" subtitle="Add the basics now; you can build the form and publish afterwards." />
      {orgs && editable.length === 0 ? (
        <Alert>You only have view access, so you cannot create events.</Alert>
      ) : (
        orgs && (
          <EventForm
            event={null}
            orgs={editable}
            submitLabel="Create event"
            onSubmit={(payload) => post<EventItem>("/events/", payload)}
            onSaved={(ev) => {
              qc.invalidateQueries({ queryKey: ["events"] });
              navigate(`/events/${ev.id}/data`);
            }}
          />
        )
      )}
    </div>
  );
}

export function EventDataPage() {
  const { event, canEdit } = useOutletContext<EventContext>();
  const qc = useQueryClient();
  const [saved, setSaved] = useState(false);

  return (
    <div className="space-y-4">
      {saved && <Alert tone="info">Saved.</Alert>}
      {!canEdit && <Alert tone="info">You have view-only access to this event.</Alert>}
      <fieldset disabled={!canEdit} className="min-w-0 space-y-4">
        {/* key: remount with fresh initial values after every save */}
        <EventForm
          key={event.updated_at}
          event={event}
          orgs={[]}
          submitLabel="Save"
          onSubmit={(payload) => patch<EventItem>(`/events/${event.id}/`, payload)}
          onSaved={(ev) => {
            qc.setQueryData(["event", ev.id], ev);
            qc.invalidateQueries({ queryKey: ["events"] });
            setSaved(true);
          }}
        />
      </fieldset>
      <CoverUpload event={event} canEdit={canEdit} />
    </div>
  );
}
