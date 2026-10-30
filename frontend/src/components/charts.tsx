import { useId } from "react";

export const PALETTE = ["hsl(var(--primary))", "hsl(var(--accent))", "hsl(var(--navy))", "hsl(152 62% 40%)", "hsl(32 92% 52%)"];

function niceMax(v: number): number {
  if (v <= 4) return 4;
  const pow = 10 ** Math.floor(Math.log10(v));
  const n = v / pow;
  return (n <= 2 ? 2 : n <= 5 ? 5 : 10) * pow;
}

const shortDate = (iso: string) =>
  new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));

/** Bars for each day plus a line for the running total. Pure SVG; a table alternative sits beside it in the pages. */
export function BarLineChart({ data, barLabel, lineLabel }: {
  data: { date: string; count: number }[];
  barLabel: string;
  lineLabel: string;
}) {
  const W = 640, H = 220, L = 38, R = 12, T = 12, B = 28;
  const cw = W - L - R, ch = H - T - B;
  const n = Math.max(1, data.length);
  const barMax = niceMax(Math.max(1, ...data.map((d) => d.count)));
  let run = 0;
  const cumulative = data.map((d) => (run += d.count));
  const lineMax = niceMax(Math.max(1, run));
  const bw = cw / n;
  const x = (i: number) => L + i * bw + bw / 2;
  const yBar = (v: number) => T + ch - (v / barMax) * ch;
  const yLine = (v: number) => T + ch - (v / lineMax) * ch;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const points = cumulative.map((v, i) => `${x(i).toFixed(1)},${yLine(v).toFixed(1)}`).join(" ");
  const mid = Math.floor((n - 1) / 2);
  const id = useId();

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full"
        aria-label={`${barLabel} per day and ${lineLabel}: ${run} in total over ${data.length} days.`}>
        {ticks.map((t) => {
          const y = T + ch - t * ch;
          return (
            <g key={`${id}-${t}`}>
              <line x1={L} x2={W - R} y1={y} y2={y} stroke="hsl(var(--border))" strokeDasharray={t === 0 ? undefined : "4 4"} />
              <text x={L - 6} y={y + 3} fontSize="10" textAnchor="end" fill="hsl(var(--muted-foreground))">{Math.round(t * barMax)}</text>
            </g>
          );
        })}
        {data.map((d, i) => (
          <rect key={d.date} x={x(i) - Math.max(2, bw * 0.6) / 2} y={yBar(d.count)} width={Math.max(2, bw * 0.6)}
            height={Math.max(0, T + ch - yBar(d.count))} rx="2" fill="hsl(var(--primary))">
            <title>{`${shortDate(d.date)}: ${d.count}`}</title>
          </rect>
        ))}
        {data.length > 1 && <polyline points={points} fill="none" stroke="hsl(var(--accent))" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />}
        {data.length > 0 && [0, mid, n - 1].map((i, k) => (
          <text key={`${i}-${k}`} x={x(i)} y={H - 8} fontSize="10" textAnchor={k === 0 ? "start" : k === 2 ? "end" : "middle"} fill="hsl(var(--muted-foreground))">
            {shortDate(data[i].date)}
          </text>
        ))}
      </svg>
      <div className="mt-2 flex items-center justify-center gap-5 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-primary" aria-hidden="true" />{barLabel}</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-accent" aria-hidden="true" />{lineLabel}</span>
      </div>
    </div>
  );
}

export interface Segment { label: string; value: number; color?: string }

/** Donut with a legend. Segments with a zero value are left out of the ring but still listed. */
export function Donut({ segments, centre, centreLabel }: { segments: Segment[]; centre: string; centreLabel: string }) {
  const total = segments.reduce((s, x) => s + x.value, 0);
  const R = 15.9155; // circumference 100, so a segment's length is its percentage
  let offset = 25; // start at 12 o'clock
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative h-40 w-40 shrink-0">
        <svg viewBox="0 0 42 42" role="img" className="h-full w-full -rotate-0"
          aria-label={`${centreLabel}: ${segments.map((s) => `${s.label} ${s.value}`).join(", ")}`}>
          <circle cx="21" cy="21" r={R} fill="none" stroke="hsl(var(--muted))" strokeWidth="6" />
          {total > 0 && segments.map((s, i) => {
            const pct = (s.value / total) * 100;
            const el = pct > 0 ? (
              <circle key={s.label} cx="21" cy="21" r={R} fill="none" stroke={s.color ?? PALETTE[i % PALETTE.length]} strokeWidth="6"
                strokeDasharray={`${pct} ${100 - pct}`} strokeDashoffset={offset}>
                <title>{`${s.label}: ${s.value}`}</title>
              </circle>
            ) : null;
            offset -= pct;
            return el;
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold leading-none">{centre}</span>
          <span className="mt-1 text-[11px] text-muted-foreground">{centreLabel}</span>
        </div>
      </div>
      <ul className="min-w-[10rem] flex-1 space-y-2 text-sm">
        {segments.map((s, i) => (
          <li key={s.label} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2">
              <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: s.color ?? PALETTE[i % PALETTE.length] }} aria-hidden="true" />
              <span className="truncate text-muted-foreground">{s.label}</span>
            </span>
            <span className="font-semibold">{s.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
