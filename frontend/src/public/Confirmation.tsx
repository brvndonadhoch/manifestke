import { Button } from "@/components/ui/button";
import { formatInZone } from "@/lib/tz";
import type { Confirmation } from "./publicApi";

export default function ConfirmationScreen({ data, onAnother }: { data: Confirmation; onAnother: () => void }) {
  const { event } = data;
  return (
    <section aria-labelledby="done-title" className="space-y-4 rounded-lg border bg-background p-5 shadow-sm">
      <h2 id="done-title" tabIndex={-1} className="text-xl font-semibold" ref={(el) => el?.focus()}>
        You are registered
      </h2>
      <p className="text-sm">
        {event.name} · {formatInZone(event.starts_at, event.timezone)}
        {event.location && ` · ${event.location}`}
      </p>
      <div>
        <h3 className="text-sm font-semibold">{data.registrations.length > 1 ? "Your tickets" : "Your ticket"}</h3>
        <ul className="mt-2 divide-y rounded-md border">
          {data.registrations.map((r) => (
            <li key={r.ticket_code} className="flex items-center justify-between gap-3 px-3 py-3 text-sm">
              <div className="space-y-1">
                <div>{r.name || "Participant"}</div>
                <code className="rounded bg-muted px-2 py-0.5 font-mono tracking-wider">{r.ticket_code}</code>
              </div>
              <img src={`/api/v1/public/registrations/${r.ticket_code}/qr.png`} width={112} height={112}
                alt={`QR code for ticket ${r.ticket_code}`} loading="lazy" />
            </li>
          ))}
        </ul>
      </div>
      {data.buyer_email && (
        <p className="text-sm text-muted-foreground">A confirmation will be emailed to {data.buyer_email}. Keep your ticket code safe.</p>
      )}
      <Button variant="outline" onClick={onAnother}>Register someone else</Button>
    </section>
  );
}
