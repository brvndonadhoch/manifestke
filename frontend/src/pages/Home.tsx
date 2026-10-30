import { CalendarCheck, CalendarDays, ChevronLeft, ChevronRight, MapPin, Plus, Ticket, UserCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { BarLineChart, Donut, PALETTE } from "@/components/charts";
import PageHeader from "@/components/PageHeader";
import { buttonVariants } from "@/components/ui/button";
import { Alert, Card, Spinner } from "@/components/ui/misc";
import { ProgressBar, StatCard } from "@/components/ui/stat";
import { useMe, useOrgs, useOverview } from "@/lib/queries";
import { browserTimeZone, formatInZone } from "@/lib/tz";
import { cn } from "@/lib/utils";

export default function HomePage() {
  const { data: me } = useMe();
  const { data: orgs } = useOrgs();
  const q = useOverview(browserTimeZone());
  const [i, setI] = useState(0);
  const canCreate = (orgs ?? []).some((o) => o.role !== "viewer");
  const first = (me?.full_name || "").split(" ")[0];

  if (q.isLoading) return <Spinner label="Loading dashboard" />;
  if (q.isError || !q.data) return <Alert>Could not load the dashboard.</Alert>;
  const d = q.data;
  const checkedPct = d.registrations.total ? Math.round((100 * d.registrations.checked_in) / d.registrations.total) : 0;
  const upcoming = d.upcoming[Math.min(i, Math.max(0, d.upcoming.length - 1))];

  return (
    <div className="space-y-5">
      <PageHeader
        title={first ? `Welcome back, ${first}` : "Dashboard"}
        subtitle="How your events are doing."
        actions={canCreate && (
          <Link to="/events/new" className={cn(buttonVariants())}>
            <Plus className="h-4 w-4" aria-hidden="true" /> Create event
          </Link>
        )}
      />

      {d.events.total === 0 ? (
        <Card className="p-10 text-center">
          <CalendarDays className="mx-auto h-10 w-10 text-primary" aria-hidden="true" />
          <h2 className="mt-3 text-lg font-semibold">Create your first event</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">
            Set up the details, build the registration form, publish, and share the link.
          </p>
          {canCreate && <Link to="/events/new" className={cn(buttonVariants(), "mt-4")}>Create event</Link>}
        </Card>
      ) : (
        <>
          <div className="grid gap-5 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
            <div className="grid gap-4">
              <StatCard icon={CalendarCheck} label="Upcoming events" value={d.events.upcoming}
                note={`${d.events.published} published, ${d.events.draft} draft`} />
              <StatCard icon={Ticket} tone="accent" label="Registrations" value={d.registrations.total}
                note={`${d.registrations.last_30_days} in the last 30 days`} />
              <StatCard icon={UserCheck} tone="success" label="Checked in" value={d.registrations.checked_in}
                note={`${checkedPct}% of registrations`} />
            </div>
            <Card>
              <div className="flex items-center justify-between border-b px-5 py-4">
                <h2 className="text-base font-semibold">Registrations</h2>
                <span className="rounded-lg border px-3 py-1 text-xs text-muted-foreground">Last 30 days</span>
              </div>
              <div className="p-5">
                <BarLineChart data={d.registrations.per_day} barLabel="Per day" lineLabel="Running total" />
              </div>
            </Card>
          </div>

          <div className="grid gap-5 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
            <Card>
              <div className="border-b px-5 py-4">
                <h2 className="text-base font-semibold">Popular events</h2>
                <p className="text-xs text-muted-foreground">Share of registrations</p>
              </div>
              <div className="p-5">
                {d.popular.length ? (
                  <Donut
                    centre={String(d.popular.reduce((n, p) => n + p.registered_count, 0))}
                    centreLabel="registrations"
                    segments={d.popular.map((p, k) => ({ label: p.name, value: p.registered_count, color: PALETTE[k % PALETTE.length] }))}
                  />
                ) : (
                  <p className="py-8 text-center text-sm text-muted-foreground">No registrations yet.</p>
                )}
              </div>
            </Card>

            <Card>
              <div className="flex items-center justify-between border-b px-5 py-4">
                <h2 className="text-base font-semibold">Upcoming event</h2>
                {d.upcoming.length > 1 && (
                  <div className="flex gap-1">
                    <button type="button" aria-label="Previous event" disabled={i === 0} onClick={() => setI(i - 1)}
                      className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted disabled:opacity-40">
                      <ChevronLeft className="h-5 w-5" aria-hidden="true" />
                    </button>
                    <button type="button" aria-label="Next event" disabled={i >= d.upcoming.length - 1} onClick={() => setI(i + 1)}
                      className="rounded-lg p-1.5 text-primary hover:bg-muted disabled:opacity-40">
                      <ChevronRight className="h-5 w-5" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </div>
              {upcoming ? (
                <div className="grid gap-5 p-5 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
                  {upcoming.cover_image_url ? (
                    <img src={upcoming.cover_image_url} alt="" className="h-44 w-full rounded-xl object-cover sm:h-full" />
                  ) : (
                    <div className="flex h-44 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-navy text-white sm:h-full" aria-hidden="true">
                      <CalendarDays className="h-12 w-12 opacity-80" />
                    </div>
                  )}
                  <div className="min-w-0 space-y-3">
                    <h3 className="break-words text-xl font-bold">{upcoming.name}</h3>
                    <p className="flex items-center gap-2 text-sm text-muted-foreground">
                      <CalendarDays className="h-4 w-4 shrink-0" aria-hidden="true" /> {formatInZone(upcoming.starts_at, upcoming.timezone)}
                    </p>
                    {upcoming.location && (
                      <p className="flex items-center gap-2 text-sm text-muted-foreground">
                        <MapPin className="h-4 w-4 shrink-0" aria-hidden="true" /> {upcoming.location}
                      </p>
                    )}
                    <div>
                      <div className="mb-1 flex justify-between text-xs text-muted-foreground">
                        <span>{upcoming.registered_count} registered</span>
                        <span>{upcoming.capacity ? `${upcoming.capacity} places` : "No limit"}</span>
                      </div>
                      {upcoming.capacity ? <ProgressBar label="Capacity used" value={(100 * upcoming.registered_count) / upcoming.capacity} /> : null}
                    </div>
                    <Link to={`/events/${upcoming.id}/dashboard`} className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>Open event</Link>
                  </div>
                </div>
              ) : (
                <p className="p-10 text-center text-sm text-muted-foreground">No upcoming published events. Publish one to see it here.</p>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
