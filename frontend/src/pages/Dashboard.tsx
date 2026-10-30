import { useQuery } from "@tanstack/react-query";
import { CalendarDays, MapPin, Ticket, UserCheck, UserX, Users } from "lucide-react";
import { useOutletContext } from "react-router-dom";
import { BarLineChart, Donut } from "@/components/charts";
import PageHeader from "@/components/PageHeader";
import { Alert, Card, Spinner } from "@/components/ui/misc";
import { ProgressBar, StatCard } from "@/components/ui/stat";
import { get } from "@/lib/api";
import { formatInZone } from "@/lib/tz";
import type { DashboardData } from "@/types/participants";
import type { EventContext } from "./EventPages";

export default function DashboardPage() {
  const { event } = useOutletContext<EventContext>();
  const q = useQuery({
    queryKey: ["dashboard", event.id],
    queryFn: () => get<DashboardData>(`/events/${event.id}/dashboard/`),
    refetchInterval: 30_000,
  });
  if (q.isLoading) return <Spinner label="Loading overview" />;
  if (q.isError || !q.data) return <Alert>Could not load the overview.</Alert>;
  const d = q.data;
  const checkedPct = d.registrations ? Math.round((100 * d.checked_in) / d.registrations) : 0;
  const waiting = Math.max(0, d.registrations - d.checked_in);

  return (
    <div className="space-y-5">
      <PageHeader title="Overview" subtitle="Registrations and attendance for this event." />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={Ticket} label="Registrations" value={d.registrations} note={`${d.orders} ${d.orders === 1 ? "order" : "orders"}`} />
        <StatCard icon={UserCheck} tone="success" label="Checked in" value={d.checked_in} note={`${checkedPct}% of registrations`} />
        <StatCard icon={UserX} tone="warning" label="Cancelled" value={d.cancelled} />
        <StatCard icon={Users} tone="accent" label="Capacity used" value={d.capacity_used === null ? "No limit" : `${d.capacity_used}%`}
          note={d.capacity === null ? undefined : `${d.remaining} of ${d.capacity} places left`} />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,26rem)]">
        <Card>
          <div className="flex items-center justify-between border-b px-5 py-4">
            <h2 className="text-base font-semibold">Registrations per day</h2>
            <span className="text-xs text-muted-foreground">{d.timezone}</span>
          </div>
          <div className="p-5">
            {d.per_day.length ? (
              <>
                <BarLineChart data={d.per_day} barLabel="Per day" lineLabel="Running total" />
                <details className="mt-3 text-sm">
                  <summary className="cursor-pointer text-primary">Show as a table</summary>
                  <table className="mt-2 w-full max-w-xs text-left">
                    <caption className="sr-only">Registrations per day</caption>
                    <thead><tr><th scope="col" className="py-1">Date</th><th scope="col" className="py-1">Registrations</th></tr></thead>
                    <tbody>{d.per_day.map((p) => <tr key={p.date}><td className="py-0.5">{p.date}</td><td>{p.count}</td></tr>)}</tbody>
                  </table>
                </details>
              </>
            ) : (
              <p className="py-10 text-center text-sm text-muted-foreground">No registrations yet.</p>
            )}
          </div>
        </Card>

        <Card>
          <div className="border-b px-5 py-4">
            <h2 className="text-base font-semibold">Attendance</h2>
          </div>
          <div className="space-y-5 p-5">
            <Donut
              centre={d.capacity_used === null ? String(d.registrations) : `${d.capacity_used}%`}
              centreLabel={d.capacity_used === null ? "registrations" : "capacity used"}
              segments={[
                { label: "Checked in", value: d.checked_in, color: "hsl(var(--primary))" },
                { label: "Registered, not yet in", value: waiting, color: "hsl(var(--accent))" },
                ...(d.remaining === null ? [] : [{ label: "Places available", value: d.remaining, color: "hsl(var(--navy))" }]),
              ]}
            />
            {d.capacity_used !== null && <ProgressBar label="Capacity used" value={d.capacity_used} />}
          </div>
        </Card>
      </div>

      <Card className="grid gap-5 p-5 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
        {event.cover_image_url ? (
          <img src={event.cover_image_url} alt="" className="h-36 w-full rounded-xl object-cover" />
        ) : (
          <div className="flex h-36 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-navy text-white" aria-hidden="true">
            <CalendarDays className="h-10 w-10 opacity-80" />
          </div>
        )}
        <div className="space-y-2">
          <h2 className="text-lg font-bold">{event.name}</h2>
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <CalendarDays className="h-4 w-4 shrink-0" aria-hidden="true" />
            {formatInZone(event.starts_at, event.timezone)} to {formatInZone(event.ends_at, event.timezone)}
          </p>
          {event.location && (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <MapPin className="h-4 w-4 shrink-0" aria-hidden="true" /> {event.location}
            </p>
          )}
        </div>
      </Card>
    </div>
  );
}
