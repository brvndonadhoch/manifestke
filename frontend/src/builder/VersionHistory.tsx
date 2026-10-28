import { useQuery } from "@tanstack/react-query";
import { History } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert, Card, Spinner } from "@/components/ui/misc";
import type { FormSchema } from "@/form-renderer/schema";
import { get } from "@/lib/api";

interface Row { version: number; created_at: string; created_by: string | null }

export default function VersionHistory({ eventId, currentVersion, canEdit, onLoad }: {
  eventId: number;
  currentVersion: number;
  canEdit: boolean;
  onLoad: (version: number, schema: FormSchema) => void;
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["form-versions", eventId],
    enabled: open,
    queryFn: () => get<Row[]>(`/events/${eventId}/form/versions/`),
  });

  async function load(version: number) {
    setError(null);
    try {
      const v = await get<{ schema: FormSchema }>(`/events/${eventId}/form/versions/${version}/`);
      onLoad(version, v.schema);
    } catch {
      setError("Could not load that version.");
    }
  }

  return (
    <Card>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 px-5 py-4 text-left text-base font-semibold">
        <History className="h-4 w-4" aria-hidden="true" /> Version history
        <span className="ml-auto text-xs font-normal text-muted-foreground">Current: v{currentVersion}</span>
      </button>
      {open && (
        <div className="border-t p-4">
          {error && <Alert>{error}</Alert>}
          {q.isLoading && <Spinner />}
          <ul className="divide-y text-sm">
            {q.data?.map((r) => (
              <li key={r.version} className="flex items-center justify-between gap-2 py-2">
                <span>
                  <strong>v{r.version}</strong>{r.version === currentVersion && " (current)"}
                  <span className="block text-xs text-muted-foreground">
                    {new Date(r.created_at).toLocaleString()} · {r.created_by ?? "system"}
                  </span>
                </span>
                {canEdit && r.version !== currentVersion && (
                  <Button size="sm" variant="outline" onClick={() => load(r.version)}>Load into editor</Button>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted-foreground">
            Loading an old version only fills the editor. Nothing changes until you save, and saving creates a new version.
            Registrations always keep the version they were made with.
          </p>
        </div>
      )}
    </Card>
  );
}
