import { useEffect, useState } from "react";
import { formatInZone } from "@/lib/tz";
import ConfirmationScreen from "./Confirmation";
import { fetchEvent, type Confirmation, type PublicEvent } from "./publicApi";
import RegistrationForm from "./RegistrationForm";

type View =
  | { kind: "loading" }
  | { kind: "notfound" }
  | { kind: "error" }
  | { kind: "ready"; event: PublicEvent }
  | { kind: "done"; event: PublicEvent; confirmation: Confirmation };

const slugFromPath = () => decodeURIComponent(window.location.pathname.match(/^\/e\/([^/]+)/)?.[1] ?? "");
const storageKey = (slug: string) => `reg:${slug}`;

function loadSaved(slug: string): Confirmation | null {
  try {
    const raw = sessionStorage.getItem(storageKey(slug));
    return raw ? (JSON.parse(raw) as Confirmation) : null;
  } catch {
    return null;
  }
}

function EventCard({ event }: { event: PublicEvent }) {
  const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", timeZone: event.timezone }).format(new Date(event.starts_at));
  const month = new Intl.DateTimeFormat("en-GB", { month: "long", timeZone: event.timezone }).format(new Date(event.starts_at));
  const time = new Intl.DateTimeFormat("en-GB", { timeStyle: "short", timeZone: event.timezone }).format(new Date(event.starts_at));
  return (
    <header className="overflow-hidden rounded-lg border bg-background shadow-sm">
      {event.cover_image_url && (
        <img src={event.cover_image_url} alt="" className="h-48 w-full object-cover sm:h-64" loading="eager" decoding="async" />
      )}
      <div className="flex items-start justify-between gap-4 p-5">
        <div className="min-w-0">
          <h1 className="break-words text-2xl font-bold uppercase tracking-wide">{event.name}</h1>
          {event.location && <p className="mt-1 text-muted-foreground">{event.location}</p>}
          <p className="mt-2 text-sm text-muted-foreground">
            {formatInZone(event.starts_at, event.timezone)} to {formatInZone(event.ends_at, event.timezone)}
          </p>
        </div>
        <div className="shrink-0 text-right font-semibold text-primary" aria-hidden="true">
          <div className="text-3xl leading-none">{day}</div>
          <div className="text-xs uppercase">{month}</div>
          <div className="text-xs">{time}</div>
        </div>
      </div>
    </header>
  );
}

function Notice({ title, children }: { title: string; children?: string }) {
  return (
    <div role="status" className="rounded-lg border bg-background p-6 text-center shadow-sm">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <p className="mt-1 text-sm text-muted-foreground">{children}</p>}
    </div>
  );
}

export default function PublicApp() {
  const slug = slugFromPath();
  const [view, setView] = useState<View>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchEvent(slug)
      .then((event) => {
        if (cancelled) return;
        if (!event) return setView({ kind: "notfound" });
        document.title = event.name;
        const saved = loadSaved(slug);
        setView(saved ? { kind: "done", event, confirmation: saved } : { kind: "ready", event });
      })
      .catch(() => !cancelled && setView({ kind: "error" }));
    return () => {
      cancelled = true;
    };
  }, [slug]);

  function done(event: PublicEvent, confirmation: Confirmation) {
    try {
      sessionStorage.setItem(storageKey(slug), JSON.stringify(confirmation));
    } catch {
      /* private mode: the confirmation still shows for this visit */
    }
    setView({ kind: "done", event, confirmation });
  }

  function another(event: PublicEvent) {
    try {
      sessionStorage.removeItem(storageKey(slug));
    } catch {
      /* ignore */
    }
    setView({ kind: "ready", event });
  }

  return (
    <main className="mx-auto max-w-xl space-y-4 p-4 sm:py-8">
      {view.kind === "loading" && <p role="status" className="p-8 text-center text-sm text-muted-foreground">Loading…</p>}
      {view.kind === "notfound" && <Notice title="Event not found">This page does not exist or is not open yet.</Notice>}
      {view.kind === "error" && <Notice title="Something went wrong">Please reload the page in a moment.</Notice>}
      {(view.kind === "ready" || view.kind === "done") && <EventCard event={view.event} />}
      {view.kind === "ready" && view.event.status === "sold_out" && <Notice title="Sold out">There are no places left for this event.</Notice>}
      {view.kind === "ready" && view.event.status === "closed" && <Notice title="Registration closed">This event has already taken place.</Notice>}
      {view.kind === "ready" && view.event.status === "open" && (
        <RegistrationForm event={view.event} onDone={(c) => done(view.event, c)} />
      )}
      {view.kind === "done" && <ConfirmationScreen data={view.confirmation} onAnother={() => another(view.event)} />}
      <footer className="pt-2 text-center text-xs text-muted-foreground">Registration by Manifest.KE</footer>
    </main>
  );
}
