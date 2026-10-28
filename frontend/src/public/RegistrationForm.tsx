import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { FieldsRenderer } from "@/form-renderer/FieldsRenderer";
import type { FormField, Section, Value, Values } from "@/form-renderer/schema";
import { isVisible } from "@/form-renderer/validate";
import { postRegistration, uploadFile, UploadError, type Confirmation, type PublicEvent } from "./publicApi";
import { buildAnswers, mapServerErrors, newIdempotencyKey, validateAll } from "./submission";
import Turnstile from "./Turnstile";

type Errors = Record<string, string>;

class UploadFailure extends Error {
  constructor(public section: Section, public index: number, public key: string, message: string) {
    super(message);
  }
}

interface Props {
  event: PublicEvent;
  onDone: (confirmation: Confirmation) => void;
}

export default function RegistrationForm({ event, onDone }: Props) {
  const schema = event.form.schema;
  const [qty, setQty] = useState(1);
  const [participants, setParticipants] = useState<Values[]>([{}]);
  const [buyer, setBuyer] = useState<Values>({});
  const [pErrors, setPErrors] = useState<Errors[]>([{}]);
  const [bErrors, setBErrors] = useState<Errors>({});
  const [summary, setSummary] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [resetSignal, setResetSignal] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [focusTick, setFocusTick] = useState(0);
  // One key per form session: retrying after a dropped connection can never register twice.
  const idemKey = useRef(newIdempotencyKey());

  useEffect(() => {
    if (focusTick) document.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [focusTick]);

  function changeQty(n: number) {
    setQty(n);
    setParticipants((prev) => Array.from({ length: n }, (_, i) => prev[i] ?? {}));
    setPErrors((prev) => Array.from({ length: n }, (_, i) => prev[i] ?? {}));
  }

  function clearError(setter: (fn: (e: Errors) => Errors) => void, key: string) {
    setter((e) => {
      if (!(key in e)) return e;
      const { [key]: _gone, ...rest } = e;
      return rest;
    });
  }

  const changeParticipant = (i: number) => (key: string, value: Value) => {
    setParticipants((all) => all.map((v, j) => (j === i ? { ...v, [key]: value } : v)));
    setPErrors((all) => all.map((e, j) => (j === i && key in e ? Object.fromEntries(Object.entries(e).filter(([k]) => k !== key)) : e)));
  };
  const changeBuyer = (key: string, value: Value) => {
    setBuyer((v) => ({ ...v, [key]: value }));
    clearError(setBErrors, key);
  };

  async function withUploads(section: Section, index: number, fields: FormField[], values: Values): Promise<Values> {
    const out: Values = { ...values };
    for (const f of fields) {
      const v = values[f.key];
      if (f.type === "file" && v instanceof File && isVisible(f, values)) {
        try {
          out[f.key] = await uploadFile(event.slug, section, f.key, v);
        } catch (e) {
          throw new UploadFailure(section, index, f.key, e instanceof UploadError ? e.message : "Could not upload the file.");
        }
      }
    }
    return out;
  }

  function failAndFocus(message: string) {
    setSummary(message);
    setFocusTick((t) => t + 1);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setSummary(null);

    const check = validateAll(schema, participants, buyer);
    if (check.count) {
      setPErrors(check.participants);
      setBErrors(check.buyer);
      failAndFocus(`Please fix ${check.count} ${check.count === 1 ? "problem" : "problems"} before continuing.`);
      return;
    }
    if (event.turnstile_site_key && !token) {
      setSummary("Please complete the verification below, then press Continue again.");
      return;
    }

    try {
      setBusy("Uploading files…");
      const readyParticipants: Values[] = [];
      for (let i = 0; i < participants.length; i++) {
        readyParticipants.push(await withUploads("participant", i, schema.participant, participants[i]));
      }
      const readyBuyer = await withUploads("buyer", 0, schema.buyer, buyer);

      setBusy("Registering…");
      const res = await postRegistration(
        event.slug,
        {
          participants: readyParticipants.map((v) => buildAnswers(schema.participant, v)),
          buyer: buildAnswers(schema.buyer, readyBuyer),
          turnstile_token: token,
        },
        idemKey.current,
      );

      if (res.status === 200 || res.status === 201) {
        onDone(res.data as Confirmation);
        return;
      }

      // The challenge token is single-use, so every failed attempt asks for a fresh one.
      setToken(null);
      setResetSignal((n) => n + 1);

      if (res.status === 400 || res.status === 409) {
        const mapped = mapServerErrors(res.data, participants.length);
        setPErrors(mapped.participants);
        setBErrors(mapped.buyer);
        failAndFocus(mapped.top ?? "Please check the highlighted fields.");
      } else if (res.status === 403) {
        setSummary("We could not verify that you are human. Please try again.");
      } else if (res.status === 404) {
        setSummary("This event is no longer open for registration.");
      } else if (res.status === 429) {
        setSummary("Too many attempts. Please wait a minute and try again.");
      } else {
        setSummary("Something went wrong on our side. Your registration may not have gone through. Please try again; you will not be registered twice.");
      }
    } catch (err) {
      setToken(null);
      setResetSignal((n) => n + 1);
      if (err instanceof UploadFailure) {
        const msg = { [err.key]: err.message };
        if (err.section === "buyer") setBErrors(msg);
        else setPErrors((all) => all.map((x, j) => (j === err.index ? msg : x)));
        failAndFocus(err.message);
      } else {
        setSummary("We could not reach the server. Check your connection and try again; you will not be registered twice.");
      }
    } finally {
      setBusy(null);
    }
  }

  const sectionTitle = (i: number) => (qty > 1 ? `Participant ${i + 1} of ${qty}` : "Participant");

  return (
    <form onSubmit={submit} noValidate aria-labelledby="reg-title" className="space-y-5 rounded-lg border bg-background p-5 shadow-sm">
      <h2 id="reg-title" className="text-xl font-semibold">Registration</h2>

      <div aria-live="polite">{summary && <Alert>{summary}</Alert>}</div>

      {event.max_tickets > 1 && (
        <Field label="Number of tickets" htmlFor="qty">
          <Select id="qty" value={qty} disabled={!!busy} onChange={(e) => changeQty(Number(e.target.value))}>
            {Array.from({ length: event.max_tickets }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </Select>
        </Field>
      )}

      {schema.participant.length > 0 &&
        participants.map((values, i) => (
          <section key={i} aria-labelledby={`p${i}-title`} className="rounded-md border">
            <h3 id={`p${i}-title`} className="border-b bg-muted/40 px-4 py-2.5 text-sm font-semibold">{sectionTitle(i)}</h3>
            <div className="p-4">
              <FieldsRenderer idPrefix={`p${i}`} fields={schema.participant} values={values} errors={pErrors[i] ?? {}}
                disabled={!!busy} onChange={changeParticipant(i)} />
            </div>
          </section>
        ))}

      {schema.buyer.length > 0 && (
        <section aria-labelledby="buyer-title" className="rounded-md border">
          <h3 id="buyer-title" className="border-b bg-muted/40 px-4 py-2.5 text-sm font-semibold">Buyer</h3>
          <div className="p-4">
            <FieldsRenderer idPrefix="buyer" fields={schema.buyer} values={buyer} errors={bErrors} disabled={!!busy}
              onChange={changeBuyer} />
          </div>
        </section>
      )}

      {event.turnstile_site_key && (
        <Turnstile siteKey={event.turnstile_site_key} onToken={setToken} resetSignal={resetSignal} />
      )}

      <div className="flex justify-end">
        <Button type="submit" className="w-full px-8 sm:w-auto" disabled={!!busy}>{busy ?? "Continue"}</Button>
      </div>
    </form>
  );
}
