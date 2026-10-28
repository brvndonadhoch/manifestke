import { Eye } from "lucide-react";
import { useState } from "react";
import { FieldsRenderer } from "@/form-renderer/FieldsRenderer";
import type { FormSchema, Value, Values } from "@/form-renderer/schema";
import { Card } from "@/components/ui/misc";

/** Live preview: the same renderer the public registration page uses. Answers here are never sent anywhere. */
export default function FormPreview({ schema }: { schema: FormSchema }) {
  const [participant, setParticipant] = useState<Values>({});
  const [buyer, setBuyer] = useState<Values>({});
  const set = (setter: typeof setParticipant) => (key: string, value: Value) => setter((cur) => ({ ...cur, [key]: value }));

  return (
    <Card aria-label="Preview of your form">
      <div className="flex items-center gap-2 border-b px-4 py-3 text-sm font-semibold">
        <Eye className="h-4 w-4" aria-hidden="true" /> Preview of your form
      </div>
      <div className="space-y-4 p-4">
        <section aria-labelledby="pv-participant" className="rounded-md border">
          <h3 id="pv-participant" className="border-b bg-muted/40 px-3 py-2 text-sm font-semibold">Participant</h3>
          <div className="p-3">
            {schema.participant.length ? (
              <FieldsRenderer idPrefix="pv-p" fields={schema.participant} values={participant} onChange={set(setParticipant)} />
            ) : <p className="text-sm text-muted-foreground">No participant fields.</p>}
          </div>
        </section>
        <section aria-labelledby="pv-buyer" className="rounded-md border">
          <h3 id="pv-buyer" className="border-b bg-muted/40 px-3 py-2 text-sm font-semibold">Buyer</h3>
          <div className="p-3">
            {schema.buyer.length ? (
              <FieldsRenderer idPrefix="pv-b" fields={schema.buyer} values={buyer} onChange={set(setBuyer)} />
            ) : <p className="text-sm text-muted-foreground">No buyer fields.</p>}
          </div>
        </section>
        <p className="text-xs text-muted-foreground">
          The participant section repeats once per ticket. Try the form: conditional fields react to your answers.
        </p>
      </div>
    </Card>
  );
}
