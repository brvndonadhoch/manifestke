import { useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert, Card, CardHeader } from "@/components/ui/misc";
import { ApiError, patch, post } from "@/lib/api";
import type { EventItem } from "@/types";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

interface Presigned {
  key: string;
  upload: { url: string; fields: Record<string, string> };
}

export default function CoverUpload({ event, canEdit }: { event: EventItem; canEdit: boolean }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(key: string) {
    const updated = await patch<EventItem>(`/events/${event.id}/`, { cover_image_key: key });
    qc.setQueryData(["event", event.id], updated);
    qc.invalidateQueries({ queryKey: ["events"] });
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    setError(null);
    if (!TYPES.includes(file.type)) return setError("Use a JPEG, PNG or WebP image.");
    if (file.size > MAX_BYTES) return setError("The image must be 5 MB or smaller.");
    setBusy(true);
    try {
      const { key, upload } = await post<Presigned>(`/events/${event.id}/cover-upload-url/`, { content_type: file.type });
      const form = new FormData();
      Object.entries(upload.fields).forEach(([k, v]) => form.append(k, v));
      form.append("file", file); // S3 requires the file to be the last field
      const res = await fetch(upload.url, { method: "POST", body: form });
      if (!res.ok) throw new Error("Upload rejected");
      await save(key);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 503
          ? "Image uploads are not configured on this server yet."
          : "Could not upload the image. Try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await save("");
    } catch {
      setError("Could not remove the image.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader title="Cover image" description="JPEG, PNG or WebP, up to 5 MB." />
      <div className="space-y-3 p-5">
        {error && <Alert>{error}</Alert>}
        {event.cover_image_url ? (
          <img src={event.cover_image_url} alt={`Cover for ${event.name}`} className="max-h-56 rounded-md object-cover" />
        ) : (
          <p className="text-sm text-muted-foreground">No cover image yet.</p>
        )}
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-md border border-primary px-3 text-sm font-medium text-primary hover:bg-primary/5 focus-within:ring-2 focus-within:ring-ring">
              <ImagePlus className="h-4 w-4" aria-hidden="true" />
              {event.cover_image_key ? "Replace image" : "Upload image"}
              <input type="file" accept={TYPES.join(",")} className="sr-only" disabled={busy}
                onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ""; }} />
            </label>
            {event.cover_image_key && (
              <Button variant="ghost" size="sm" disabled={busy} onClick={remove}>
                <Trash2 className="h-4 w-4" aria-hidden="true" /> Remove
              </Button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
