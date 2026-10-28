import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { addField, moveField, removeField, updateField } from "@/builder/schemaOps";
import FormPreview from "@/builder/FormPreview";
import SectionEditor from "@/builder/SectionEditor";
import VersionHistory from "@/builder/VersionHistory";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Alert, Card, CardHeader, Spinner } from "@/components/ui/misc";
import type { FieldType, FormField, FormPayload, FormSchema, Section } from "@/form-renderer/schema";
import { ApiError, fieldErrors, formError, get, put } from "@/lib/api";
import { useUnsavedChanges } from "@/lib/hooks";
import type { EventContext } from "./EventPages";

interface Draft { name: string; schema: FormSchema }

export default function FormBuilderPage() {
  const { event, canEdit } = useOutletContext<EventContext>();
  const qc = useQueryClient();
  const formQ = useQuery({
    queryKey: ["form", event.id],
    queryFn: () => get<FormPayload>(`/events/${event.id}/form/`),
    refetchOnMount: "always",
  });
  const server = formQ.data;
  const [draft, setDraft] = useState<Draft | null>(null);
  const [notices, setNotices] = useState<string[]>([]);

  useEffect(() => {
    if (server && draft === null) setDraft({ name: server.name, schema: server.schema });
  }, [server, draft]);

  const dirty = !!(draft && server && JSON.stringify(draft) !== JSON.stringify({ name: server.name, schema: server.schema }));
  useUnsavedChanges(dirty);

  const save = useMutation({
    mutationFn: () =>
      put<FormPayload>(`/events/${event.id}/form/`, {
        name: draft!.name.trim() || "Registration form",
        base_version: server!.current_version,
        schema: draft!.schema,
      }),
    onSuccess: (res) => {
      qc.setQueryData(["form", event.id], res);
      setDraft({ name: res.name, schema: res.schema });
      setNotices([]);
      qc.invalidateQueries({ queryKey: ["form-versions", event.id] });
    },
  });

  if (formQ.isLoading || !draft || !server) {
    if (formQ.isError) return <Alert>Could not load the form.</Alert>;
    return <Spinner label="Loading form" />;
  }

  const conflict = save.error instanceof ApiError && save.error.status === 409;
  const schemaError = fieldErrors(save.error).schema;
  const otherError = conflict ? null : formError(save.error);

  const notify = (cleared: string[]) => {
    if (cleared.length) {
      setNotices((n) => [...n, `A visibility condition was removed from: ${cleared.join(", ")}. Conditions can only use fields above the field.`]);
    }
  };
  const setSchema = (schema: FormSchema) => setDraft({ ...draft, schema });

  const onAdd = (section: Section) => (type: FieldType) => {
    const r = addField(draft.schema, section, type);
    setSchema(r.schema);
    return r.key;
  };
  const onUpdate = (section: Section) => (key: string, patch: Partial<FormField>) =>
    setSchema(updateField(draft.schema, section, key, patch));
  const onRemove = (section: Section) => (key: string) => {
    const r = removeField(draft.schema, section, key);
    setSchema(r.schema);
    notify(r.cleared);
  };
  const onMove = (section: Section) => (from: number, to: number) => {
    const r = moveField(draft.schema, section, from, to);
    setSchema(r.schema);
    notify(r.cleared);
  };

  async function reload() {
    if (dirty && !window.confirm("Discard your changes and load the latest saved form?")) return;
    save.reset();
    const res = await formQ.refetch();
    if (res.data) setDraft({ name: res.data.name, schema: res.data.schema });
    setNotices([]);
  }

  const sections: { section: Section; title: string; description: string }[] = [
    { section: "participant", title: "Participant form", description: "This information will be requested for each ticket in the order." },
    { section: "buyer", title: "Buyer form", description: "This information will be requested only once per order." },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-background px-5 py-3 shadow-sm">
        <div>
          <h1 className="text-lg font-semibold">Forms</h1>
          <p className="text-xs text-muted-foreground">
            Version {server.current_version}
            {server.updated_by && ` · last saved by ${server.updated_by}`}
          </p>
        </div>
        <div className="flex items-center gap-3">
          {dirty && <span className="text-sm text-muted-foreground">Unsaved changes</span>}
          {canEdit && (
            <Button disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
              {save.isPending ? "Saving…" : "Save"}
            </Button>
          )}
        </div>
      </div>

      {!canEdit && <Alert tone="info">You have view-only access, so the form cannot be changed.</Alert>}
      {save.isSuccess && !dirty && <Alert tone="info">Saved as version {server.current_version}.</Alert>}
      {conflict && (
        <Alert>
          Someone else saved a newer version of this form. <Button variant="link" className="h-auto p-0" onClick={reload}>Load the latest version</Button> (this discards your unsaved changes).
        </Alert>
      )}
      {schemaError && <Alert>{schemaError}</Alert>}
      {otherError && <Alert>{otherError}</Alert>}
      {notices.map((n, i) => <Alert key={i} tone="info">{n}</Alert>)}

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,22rem)]">
        <div className="space-y-4">
          <Card>
            <CardHeader title="Information" description="The name of the form is only visible in your back office." />
            <div className="p-5">
              <Field label="Form name" htmlFor="form-name">
                <Input id="form-name" value={draft.name} maxLength={150} placeholder="Registration form" disabled={!canEdit}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              </Field>
            </div>
          </Card>

          {sections.map((s) => (
            <SectionEditor key={s.section} section={s.section} title={s.title} description={s.description}
              fields={draft.schema[s.section]} disabled={!canEdit}
              onAdd={onAdd(s.section)} onUpdate={onUpdate(s.section)} onRemove={onRemove(s.section)} onMove={onMove(s.section)} />
          ))}

          <VersionHistory eventId={event.id} currentVersion={server.current_version} canEdit={canEdit}
            onLoad={(version, schema) => {
              setSchema(schema);
              setNotices((n) => [...n, `Loaded version ${version} into the editor. Save to make it the current version.`]);
            }} />
        </div>

        <div className="xl:sticky xl:top-4">
          <FormPreview schema={draft.schema} />
        </div>
      </div>
    </div>
  );
}
