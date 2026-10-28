import { useQuery } from "@tanstack/react-query";
import { useOutletContext } from "react-router-dom";
import { Alert, Card, Spinner } from "@/components/ui/misc";
import { get } from "@/lib/api";
import type { DashboardData } from "@/types/participants";
import type { EventContext } from "./EventPages";

function Stat({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <Card className="p-4">
      <div className="text-xs uppercase text-muted-foreground">{label}</div>
      <div className="mt-1 text-3xl font-bold">{value}</div>
      {note && <div className="mt-0.5 text-xs text-muted-foreground">{note}</div>}
    </Card>
  );
}

function Bars({ data }: { data: DashboardData["per_day"] }) {
  const W = 640, H = 180, pad = 26;
  const max = Math.max(1, ...data.map((d) => d.count));
  const bw = (W - pad * 2) / data.length;
  const total = data.reduce((n, d) => n + d.count, 0);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full text-primary"
        aria-label={`Registrations per day: ${total} in total over ${data.length} days, busiest day ${max}.`}>
        {data.map((d, i) => {
          const h = (d.count / max) * (H - pad * 2);
          return (
            <rect key={d.date} x={pad + i * bw + 1} y={H - pad - h} width={Math.max(1, bw - 2)} height={h} fill="currentColor">
              <title>{`${d.date}: ${d.count}`}</title>
            </rect>
          );
        })}
        <line x1={pad} x2={W - pad} y1={H - pad} y2={H - pad} stroke="currentColor" opacity="0.3" />
        <text x={pad} y={H - 8} fontSize="10" fill="currentColor">{data[0].date}</text>
        <text x={W - pad} y={H - 8} fontSize="10" textAnchor="end" fill="currentColor">{data[data.length - 1].date}</text>
        <text x={pad - 4} y={14} fontSize="10" textAnchor="end" fill="currentColor">{max}</text>
      </svg>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-primary">Show as a table</summary>
        <table className="mt-2 w-full max-w-xs text-left">
          <caption className="sr-only">Registrations per day</caption>
          <thead><tr><th scope="col" className="py-1">Date</th><th scope="col" className="py-1">Registrations</th></tr></thead>
          <tbody>{data.map((d) => <tr key={d.date}><td className="py-0.5">{d.date}</td><td>{d.count}</td></tr>)}</tbody>
        </table>
      </details>
    </>
  );
}

export default function DashboardPage() {
  const { event } = useOutletContext<EventContext>();
  const q = useQuery({
    queryKey: ["dashboard", event.id],
    queryFn: () => get<DashboardData>(`/events/${event.id}/dashboard/`),
    refetchInterval: 30_000,
  });
  if (q.isLoading) return <Spinner label="Loading dashboard" />;
  if (q.isError || !q.data) return <Alert>Could not load the dashboard.</Alert>;
  const d = q.data;
  const checkedPct = d.registrations ? Math.round((100 * d.checked_in) / d.registrations) : 0;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Dashboard</h1>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Registrations" value={d.registrations} note={`${d.orders} ${d.orders === 1 ? "order" : "orders"}`} />
        <Stat label="Checked in" value={d.checked_in} note={`${checkedPct}% of registrations`} />
        <Stat label="Cancelled" value={d.cancelled} />
        <Stat label="Capacity used" value={d.capacity_used === null ? "No limit" : `${d.capacity_used}%`}
          note={d.capacity === null ? undefined : `${d.remaining} of ${d.capacity} places left`} />
      </div>
      {d.capacity_used !== null && (
        <div role="progressbar" aria-label="Capacity used" aria-valuenow={Math.min(100, d.capacity_used)} aria-valuemin={0} aria-valuemax={100}
          className="h-2 overflow-hidden rounded-full bg-muted-foreground/20">
          <div className="h-full bg-primary" style={{ width: `${Math.min(100, d.capacity_used)}%` }} />
        </div>
      )}
      <Card>
        <div className="border-b px-5 py-3 text-sm font-semibold">Registrations per day ({d.timezone})</div>
        <div className="p-4">
          {d.per_day.length ? <Bars data={d.per_day} /> : <p className="py-8 text-center text-sm text-muted-foreground">No registrations yet.</p>}
        </div>
      </Card>
    </div>
  );
}
