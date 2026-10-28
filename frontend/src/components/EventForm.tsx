import { useQuery } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Alert, Card, CardHeader } from "@/components/ui/misc";
import { fieldErrors, formError, get } from "@/lib/api";
import { useDebounced, useUnsavedChanges } from "@/lib/hooks";
import { allTimeZones, browserTimeZone, isoToZonedLocal, zonedLocalToIso } from "@/lib/tz";
import { slugify } from "@/lib/utils";
import type { EventItem, Org } from "@/types";

interface Values {
  name: string;
  slug: string;
  startsLocal: string;
  endsLocal: string;
  timezone: string;
  location: string;
  capacity: string;
  maxTickets: string;
  organizationId: string;
}

function initialValues(ev: EventItem | null, orgs: Org[]): Values {
  if (ev) {
    return {
      name: ev.name,
      slug: ev.slug,
      startsLocal: isoToZonedLocal(ev.starts_at, ev.timezone),
      endsLocal: isoToZonedLocal(ev.ends_at, ev.timezone),
      timezone: ev.timezone,
      location: ev.location,
      capacity: ev.capacity === null ? "" : String(ev.capacity),
      maxTickets: String(ev.max_tickets_per_order),
      organizationId: String(ev.organization),
    };
  }
  const tz = browserTimeZone();
  const tomorrow = isoToZonedLocal(new Date(Date.now() + 86_400_000).toISOString(), tz).slice(0, 10);
  return {
    name: "", slug: "", startsLocal: `${tomorrow}T18:00`, endsLocal: `${tomorrow}T21:00`, timezone: tz,
    location: "", capacity: "", maxTickets: "10", organizationId: orgs[0] ? String(orgs[0].id) : "",
  };
}

interface Props {
  event: EventItem | null;
  orgs: Org[]; // organizations the user can create events in
  submitLabel: string;
  onSubmit: (payload: Record<string, unknown>) => Promise<EventItem>;
  onSaved: (saved: EventItem) => void;
}

export default function EventForm({ event, orgs, submitLabel, onSubmit, onSaved }: Props) {
  const [initial] = useState(() => JSON.stringify(initialValues(event, orgs)));
  const [v, setV] = useState<Values>(() => JSON.parse(initial));
  const [slugTouched, setSlugTouched] = useState(!!event);
  const [busy, setBusy] = useState(false);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [topError, setTopError] = useState<string | null>(null);
  const zones = useMemo(allTimeZones, []);

  const dirty = JSON.stringify(v) !== initial;
  const { markClean } = useUnsavedChanges(dirty);

  const slugLocked = event?.status === "published";
  const debouncedSlug = useDebounced(v.slug);
  const slugCheck = useQuery({
    queryKey: ["slug", debouncedSlug, event?.id ?? null],
    enabled: !slugLocked && debouncedSlug.length >= 3 && debouncedSlug !== event?.slug,
    queryFn: () =>
      get<{ available: boolean; reason: string | null }>(
        `/events/slug-available/?slug=${encodeURIComponent(debouncedSlug)}${event ? `&exclude=${event.id}` : ""}`,
      ),
  });

  const set = (k: keyof Values, value: string) => setV((cur) => ({ ...cur, [k]: value }));

  function onName(value: string) {
    setV((cur) => ({ ...cur, name: value, slug: slugTouched ? cur.slug : slugify(value) }));
  }

  let slugHint: string | undefined;
  if (slugLocked) slugHint = "The URL is locked while the event is published. Unpublish it to change it.";
  else if (slugCheck.data) {
    slugHint = slugCheck.data.available
      ? "This URL is available."
      : slugCheck.data.reason === "reserved" ? "This URL is reserved." : "This URL is already taken.";
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTopError(null);
    const local: Record<string, string> = {};
    if (!v.name.trim()) local.name = "Enter a name.";
    if (!v.startsLocal) local.starts_at = "Choose a start.";
    if (!v.endsLocal) local.ends_at = "Choose an end.";
    if (v.startsLocal && v.endsLocal && v.endsLocal <= v.startsLocal) local.ends_at = "The end must be after the start.";
    if (!event && !v.organizationId) local.organization_id = "Choose an organization.";
    setErrs(local);
    if (Object.keys(local).length) return;

    const payload: Record<string, unknown> = {
      name: v.name.trim(),
      starts_at: zonedLocalToIso(v.startsLocal, v.timezone),
      ends_at: zonedLocalToIso(v.endsLocal, v.timezone),
      timezone: v.timezone,
      location: v.location.trim(),
      capacity: v.capacity.trim() === "" ? null : Number(v.capacity),
      max_tickets_per_order: Number(v.maxTickets) || 1,
    };
    if (!slugLocked && v.slug) payload.slug = v.slug;
    if (!event) payload.organization_id = Number(v.organizationId);

    setBusy(true);
    try {
      const saved = await onSubmit(payload);
      markClean();
      onSaved(saved);
    } catch (err) {
      setErrs(fieldErrors(err));
      setTopError(formError(err));
    } finally {
      setBusy(false);
    }
  }

  const origin = window.location.origin;

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <Card>
        <CardHeader title="Event data" description="Visible to attendees on the registration page." />
        <div className="grid gap-4 p-5 sm:grid-cols-2">
          {topError && <div className="sm:col-span-2"><Alert>{topError}</Alert></div>}

          {!event && orgs.length > 1 && (
            <Field label="Organization" htmlFor="org" error={errs.organization_id} required className="sm:col-span-2">
              <Select id="org" value={v.organizationId} onChange={(e) => set("organizationId", e.target.value)}>
                {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
              </Select>
            </Field>
          )}

          <Field label="Event name" htmlFor="name" error={errs.name} required className="sm:col-span-2">
            <Input id="name" value={v.name} maxLength={200} aria-invalid={!!errs.name}
              onChange={(e) => onName(e.target.value)} />
          </Field>

          <Field label="Mini-site URL" htmlFor="slug" error={errs.slug} hint={slugHint} className="sm:col-span-2">
            <div className="flex items-center gap-2">
              <span className="whitespace-nowrap text-sm text-muted-foreground">{origin}/e/</span>
              <Input id="slug" value={v.slug} maxLength={80} disabled={slugLocked} aria-invalid={!!errs.slug}
                aria-describedby={slugHint ? "slug-hint" : undefined}
                onChange={(e) => { setSlugTouched(true); set("slug", slugify(e.target.value)); }} />
            </div>
          </Field>

          <Field label="Starts" htmlFor="starts" error={errs.starts_at} required>
            <Input id="starts" type="datetime-local" value={v.startsLocal} aria-invalid={!!errs.starts_at}
              onChange={(e) => set("startsLocal", e.target.value)} />
          </Field>
          <Field label="Ends" htmlFor="ends" error={errs.ends_at} required>
            <Input id="ends" type="datetime-local" value={v.endsLocal} aria-invalid={!!errs.ends_at}
              onChange={(e) => set("endsLocal", e.target.value)} />
          </Field>

          <Field label="Time zone" htmlFor="tz" error={errs.timezone} hint="Start and end times are in this zone.">
            <Select id="tz" value={v.timezone} onChange={(e) => set("timezone", e.target.value)}>
              {zones.map((z) => <option key={z} value={z}>{z}</option>)}
            </Select>
          </Field>
          <Field label="Location" htmlFor="location" error={errs.location}>
            <Input id="location" value={v.location} maxLength={255} onChange={(e) => set("location", e.target.value)} />
          </Field>

          <Field label="Capacity" htmlFor="capacity" error={errs.capacity}
            hint={event ? `${event.registered_count} registered so far. Leave empty for unlimited.` : "Leave empty for unlimited."}>
            <Input id="capacity" type="number" min={0} value={v.capacity} aria-invalid={!!errs.capacity}
              onChange={(e) => set("capacity", e.target.value)} />
          </Field>
          <Field label="Max tickets per order" htmlFor="max" error={errs.max_tickets_per_order}>
            <Input id="max" type="number" min={1} max={50} value={v.maxTickets}
              onChange={(e) => set("maxTickets", e.target.value)} />
          </Field>
        </div>
      </Card>

      <div className="flex items-center justify-end gap-3">
        {dirty && <span className="text-sm text-muted-foreground">Unsaved changes</span>}
        <Button type="submit" disabled={busy || (!!event && !dirty)}>{busy ? "Saving…" : submitLabel}</Button>
      </div>
    </form>
  );
}
