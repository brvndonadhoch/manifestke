import { Download } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ApiError, formError, get, post } from "@/lib/api";
import type { ExportJob } from "@/types/participants";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Starts a background export with the current filters, waits for it, then downloads the file. */
export default function ExportButtons({ eventId, filters }: { eventId: number; filters: Record<string, string> }) {
  const [busy, setBusy] = useState<"csv" | "xlsx" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(format: "csv" | "xlsx") {
    setError(null);
    setBusy(format);
    try {
      let job = await post<ExportJob>(`/events/${eventId}/exports/`, { format, ...filters });
      for (let i = 0; i < 150 && (job.status === "queued" || job.status === "running"); i++) {
        await sleep(2000);
        job = await get<ExportJob>(`/events/${eventId}/exports/${job.id}/`);
      }
      if (job.status === "failed") throw new Error(job.error || "The export failed.");
      if (job.status !== "done") throw new Error("The export is taking longer than expected. Try again in a minute.");
      const { url } = await get<{ url: string }>(`/events/${eventId}/exports/${job.id}/download/`);
      window.location.assign(url); // served as an attachment, so the page stays put
    } catch (e) {
      setError(e instanceof ApiError ? formError(e) ?? "Could not start the export." : e instanceof Error ? e.message : "The export failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex gap-2">
        {(["csv", "xlsx"] as const).map((f) => (
          <Button key={f} variant="outline" size="sm" disabled={busy !== null} onClick={() => run(f)}>
            <Download className="h-4 w-4" aria-hidden="true" />
            {busy === f ? "Preparing…" : f === "csv" ? "Export CSV" : "Export Excel"}
          </Button>
        ))}
      </div>
      {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
