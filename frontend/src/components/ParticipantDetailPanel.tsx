import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert, Spinner } from "@/components/ui/misc";
import { displayValue } from "@/form-renderer/display";
import { FieldsRenderer } from "@/form-renderer/FieldsRenderer";
import type { FormField, Value, Values } from "@/form-renderer/schema";
import { isEmpty, isVisible, validateSection } from "@/form-renderer/validate";
import { ApiError, fieldErrors, formError, get, patch, post } from "@/lib/api";
import { formatInZone } from "@/lib/tz";
import type { ParticipantDetail } from "@/types/participants";

function Answers({ fields, answers, onFile }: {
  fields: FormField[];
  answers: Record<string, unknown>;
  onFile: (fieldKey: string) => void;
}) {
  return (
    <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
      {fields.map((f) => {
        const shown = displayValue(f, answers[f.key]);
        return (
          <div key={f.key}>
            <dt className="text-xs text-muted-foreground">{f.label}</dt>
            <dd className="break-words">
              {!shown ? (
                <span className="text-muted-foreground">-</span>
              ) : f.type === "file" ? (
                <button type="button" className="text-primary underline" onClick={() => onFile(f.key)}>
                  Download {shown}
                </button>
              ) : (
                shown
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

/** Editing sends every visible field, with "" for emptied ones, because the server merges missing keys. */
function toPayload(fields: FormField[], values: Values) {
  const out: Record<string, unknown> = {};
  for (const f of fields) {
    if (!isVisible(f, values)) continue;
    const v = values[f.key];
    out[f.key] = isEmpty(f, v) ? (f.type === "checkbox" ? false : "") : typeof v === "string" ? v.trim() : v;
  }
  return out;
}

export default function ParticipantDetailPanel({ eventId, id, canEdit, timezone }: {
  eventId: number; id: number; canEdit: boolean; timezone: string;
}) {
  const qc = useQueryClient();
  const key = ["participant", eventId, id];
  const q = useQuery({ queryKey: key, queryFn: () => get<ParticipantDetail>(`/events/${eventId}/participants/${id}/`) });
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ tone: "error" | "info"; text: string } | null>(null);

  const refresh = (d?: ParticipantDetail) => {
    if (d) qc.setQueryData(key, d);
    qc.invalidateQueries({ queryKey: ["participants", eventId] });
    qc.invalidateQueries({ queryKey: ["dashboard", eventId] });
    qc.invalidateQueries({ queryKey: ["event", eventId] });
  };

  const save = useMutation({
    mutationFn: (fields: FormField[]) => patch<ParticipantDetail>(`/events/${eventId}/participants/${id}/`, { answers: toPayload(fields, values) }),
    onSuccess: (d) => {
      refresh(d);
      setEditing(false);
      setMessage({ tone: "info", text: "Saved." });
    },
    onError: (e) => {
      const server = e instanceof ApiError ? (e.data?.errors as Record<string, string> | undefined) : undefined;
      setErrors(server ?? fieldErrors(e));
      setMessage({ tone: "error", text: formError(e) ?? "Please check the highlighted fields." });
    },
  });
  const cancel = useMutation({
    mutationFn: () => post<ParticipantDetail>(`/events/${eventId}/participants/${id}/cancel/`),
    onSuccess: (d) => { refresh(d); setMessage({ tone: "info", text: "Registration cancelled. The place is available again." }); },
    onError: (e) => setMessage({ tone: "error", text: formError(e) ?? "Could not cancel." }),
  });
  const resend = useMutation({
    mutationFn: () => post<{ to: string }>(`/events/${eventId}/participants/${id}/resend/`),
    onSuccess: (r) => setMessage({ tone: "info", text: `Ticket email sent to ${r.to}.` }),
    onError: (e) => setMessage({ tone: "error", text: formError(e) ?? "Could not send the email." }),
  });

  async function openFile(section: "participant" | "buyer", fieldKey: string) {
    setMessage(null);
    try {
      const { url } = await get<{ url: string }>(`/events/${eventId}/participants/${id}/file/?section=${section}&field=${fieldKey}`);
      window.location.assign(url); // a short-lived signed link, served as an attachment
    } catch (e) {
      setMessage({ tone: "error", text: formError(e) ?? "Could not open the file." });
    }
  }

  if (q.isLoading) return <Spinner />;
  if (q.isError || !q.data) return <Alert>Could not load this participant.</Alert>;
  const d = q.data;
  const active = d.status === "confirmed";
  const editable = d.schema.participant.filter((f) => f.type !== "file"); // files are replaced by re-registering

  function startEdit() {
    setValues(d.answers as Values);
    setErrors({});
    setMessage(null);
    setEditing(true);
  }
  function submit() {
    const local = validateSection(editable, values);
    setErrors(local);
    if (Object.keys(local).length === 0) save.mutate(editable);
  }

  return (
    <div className="space-y-4 bg-muted/30 p-4">
      {message && <Alert tone={message.tone}>{message.text}</Alert>}

      <section aria-label="Participant details" className="space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">Participant (form version {d.form_version})</h3>
          {canEdit && active && !editing && <Button size="sm" variant="outline" onClick={startEdit}>Edit</Button>}
        </div>
        {editing ? (
          <div className="space-y-3">
            <FieldsRenderer idPrefix={`edit-${id}`} fields={editable} values={values} errors={errors} disabled={save.isPending}
              onChange={(k: string, v: Value) => { setValues((cur) => ({ ...cur, [k]: v })); setErrors(({ [k]: _x, ...rest }) => rest); }} />
            <div className="flex gap-2">
              <Button size="sm" disabled={save.isPending} onClick={submit}>{save.isPending ? "Saving…" : "Save changes"}</Button>
              <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => setEditing(false)}>Cancel</Button>
            </div>
          </div>
        ) : (
          <Answers fields={d.schema.participant} answers={d.answers} onFile={(k) => openFile("participant", k)} />
        )}
      </section>

      <section aria-label="Buyer details" className="space-y-2">
        <h3 className="text-sm font-semibold">Buyer</h3>
        <Answers fields={d.schema.buyer} answers={d.buyer_answers} onFile={(k) => openFile("buyer", k)} />
      </section>

      <section aria-label="Order" className="space-y-1 text-sm">
        <h3 className="text-sm font-semibold">Order #{d.order.id} · {formatInZone(d.order.created_at, timezone)}</h3>
        <ul className="divide-y rounded-md border bg-background">
          {d.order.tickets.map((t) => (
            <li key={t.id} className="flex items-center justify-between gap-2 px-3 py-1.5">
              <span>{t.name || "Participant"}{t.id === d.id && " (this ticket)"}</span>
              <span className="flex items-center gap-2">
                <code className="font-mono text-xs">{t.ticket_code}</code>
                {t.status === "cancelled" && <span className="text-xs text-destructive">cancelled</span>}
              </span>
            </li>
          ))}
        </ul>
      </section>

      {canEdit && active && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={resend.isPending} onClick={() => resend.mutate()}>
            {resend.isPending ? "Sending…" : "Resend ticket email"}
          </Button>
          <Button size="sm" variant="ghost" className="text-destructive" disabled={cancel.isPending}
            onClick={() => { if (window.confirm("Cancel this registration? The place is released and the person's email can register again.")) cancel.mutate(); }}>
            Cancel registration
          </Button>
        </div>
      )}
    </div>
  );
}
