import { Plus, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { CHOICE_TYPES, type FieldRules, type FieldType, type FormField } from "@/form-renderer/schema";
import { uniqueOptionValue } from "./schemaOps";

type RuleKind = "int" | "num" | "date" | "size";
interface RuleInput { key: keyof FieldRules; label: string; kind: RuleKind }

const RULE_INPUTS: Partial<Record<FieldType, RuleInput[]>> = {
  text: [{ key: "min_length", label: "Minimum length", kind: "int" }, { key: "max_length", label: "Maximum length", kind: "int" }],
  textarea: [{ key: "min_length", label: "Minimum length", kind: "int" }, { key: "max_length", label: "Maximum length", kind: "int" }],
  email: [{ key: "max_length", label: "Maximum length", kind: "int" }],
  phone: [{ key: "max_length", label: "Maximum length", kind: "int" }],
  number: [{ key: "min", label: "Minimum value", kind: "num" }, { key: "max", label: "Maximum value", kind: "num" }],
  date: [{ key: "min_date", label: "Earliest date", kind: "date" }, { key: "max_date", label: "Latest date", kind: "date" }],
  multiselect: [{ key: "min_selected", label: "Minimum choices", kind: "int" }, { key: "max_selected", label: "Maximum choices", kind: "int" }],
  file: [{ key: "max_size_mb", label: "Maximum size (MB)", kind: "size" }],
};

const HAS_PLACEHOLDER: FieldType[] = ["text", "textarea", "email", "phone", "number", "select", "country"];

function ExtensionsInput({ id, value, onCommit, disabled }: {
  id: string; value: string[]; onCommit: (exts: string[]) => void; disabled: boolean;
}) {
  const [text, setText] = useState(value.join(", "));
  return (
    <Input id={id} value={text} disabled={disabled} placeholder="pdf, png, jpg"
      onChange={(e) => {
        setText(e.target.value);
        onCommit(
          e.target.value.split(/[,\s]+/).map((s) => s.replace(/^\./, "").toLowerCase()).filter((s) => /^[a-z0-9]{1,8}$/.test(s)),
        );
      }} />
  );
}

interface Props {
  idPrefix: string;
  field: FormField;
  earlier: FormField[]; // fields above this one in the same section
  disabled: boolean;
  onChange: (patch: Partial<FormField>) => void;
}

export default function FieldSettings({ idPrefix, field, earlier, disabled, onChange }: Props) {
  const id = (s: string) => `${idPrefix}-${s}`;
  const rules = field.validation ?? {};
  const isChoice = CHOICE_TYPES.includes(field.type);

  function setRule(key: keyof FieldRules, raw: string, kind: RuleKind) {
    const next: Record<string, unknown> = { ...rules };
    if (raw === "") delete next[key];
    else if (kind === "date") next[key] = raw;
    else {
      const n = Number(raw);
      if (!Number.isFinite(n)) return;
      next[key] = kind === "int" ? Math.max(0, Math.trunc(n)) : n;
    }
    onChange({ validation: next as FieldRules });
  }

  function setExtensions(exts: string[]) {
    const next: FieldRules = { ...rules };
    if (exts.length) next.allowed_extensions = exts;
    else delete next.allowed_extensions;
    onChange({ validation: next });
  }

  const source = earlier.find((f) => f.key === field.visible_if?.field);

  function setConditionSource(key: string) {
    const src = earlier.find((f) => f.key === key);
    const equals = src?.type === "checkbox" ? true : src?.options[0]?.value ?? "";
    onChange({ visible_if: { field: key, equals } });
  }

  return (
    <div className="grid gap-4 border-t bg-muted/30 p-4 sm:grid-cols-2">
      <Field label="Label" htmlFor={id("label")} required className="sm:col-span-2">
        <Input id={id("label")} value={field.label} maxLength={200} disabled={disabled}
          onChange={(e) => onChange({ label: e.target.value })} />
      </Field>

      {HAS_PLACEHOLDER.includes(field.type) && (
        <Field label="Placeholder" htmlFor={id("ph")}>
          <Input id={id("ph")} value={field.placeholder} maxLength={300} disabled={disabled}
            onChange={(e) => onChange({ placeholder: e.target.value })} />
        </Field>
      )}
      <Field label="Help text" htmlFor={id("help")} className={HAS_PLACEHOLDER.includes(field.type) ? "" : "sm:col-span-2"}>
        <Textarea id={id("help")} className="min-h-[40px]" value={field.help_text} maxLength={500} disabled={disabled}
          onChange={(e) => onChange({ help_text: e.target.value })} />
      </Field>

      {isChoice && (
        <fieldset className="space-y-2 sm:col-span-2">
          <legend className="text-sm font-medium">Options</legend>
          {field.options.map((o, i) => (
            <div key={o.value} className="flex items-center gap-2">
              <Input aria-label={`Option ${i + 1}`} value={o.label} maxLength={200} disabled={disabled}
                onChange={(e) => onChange({ options: field.options.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)) })} />
              <Button size="icon" variant="ghost" aria-label={`Remove option ${i + 1}`}
                disabled={disabled || field.options.length <= 1}
                onClick={() => onChange({ options: field.options.filter((_, j) => j !== i) })}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          ))}
          <Button size="sm" variant="outline" disabled={disabled || field.options.length >= 200}
            onClick={() => {
              const label = `Option ${field.options.length + 1}`;
              onChange({ options: [...field.options, { value: uniqueOptionValue(label, field.options.map((o) => o.value)), label }] });
            }}>
            <Plus className="h-4 w-4" aria-hidden="true" /> Add option
          </Button>
        </fieldset>
      )}

      {(RULE_INPUTS[field.type] ?? []).map((r) => (
        <Field key={r.key} label={r.label} htmlFor={id(r.key)}>
          <Input id={id(r.key)} disabled={disabled}
            type={r.kind === "date" ? "date" : "number"}
            min={r.kind === "int" || r.kind === "size" ? 0 : undefined}
            value={String(rules[r.key] ?? "")}
            onChange={(e) => setRule(r.key, e.target.value, r.kind)} />
        </Field>
      ))}
      {field.type === "file" && (
        <Field label="Allowed file types" htmlFor={id("exts")} hint="Comma-separated extensions. Leave empty to allow any.">
          <ExtensionsInput id={id("exts")} value={rules.allowed_extensions ?? []} onCommit={setExtensions} disabled={disabled} />
        </Field>
      )}

      <div className="space-y-2 sm:col-span-2">
        <Field label="Visibility" htmlFor={id("vis")}>
          <Select id={id("vis")} disabled={disabled || earlier.length === 0} value={field.visible_if ? "when" : "always"}
            onChange={(e) => {
              if (e.target.value === "always") onChange({ visible_if: null });
              else if (earlier[0]) setConditionSource(earlier[0].key);
            }}>
            <option value="always">Always show</option>
            <option value="when">Show only when another answer matches…</option>
          </Select>
        </Field>
        {earlier.length === 0 && <p className="text-xs text-muted-foreground">Conditions can use fields placed above this one.</p>}
        {field.visible_if && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="When this field" htmlFor={id("cond-field")}>
              <Select id={id("cond-field")} disabled={disabled} value={field.visible_if.field}
                onChange={(e) => setConditionSource(e.target.value)}>
                {earlier.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
              </Select>
            </Field>
            <Field label="Equals" htmlFor={id("cond-equals")}>
              {source && source.options.length > 0 ? (
                <Select id={id("cond-equals")} disabled={disabled} value={String(field.visible_if.equals)}
                  onChange={(e) => onChange({ visible_if: { field: field.visible_if!.field, equals: e.target.value } })}>
                  {source.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </Select>
              ) : source?.type === "checkbox" ? (
                <Select id={id("cond-equals")} disabled={disabled} value={String(field.visible_if.equals)}
                  onChange={(e) => onChange({ visible_if: { field: field.visible_if!.field, equals: e.target.value === "true" } })}>
                  <option value="true">Checked</option>
                  <option value="false">Not checked</option>
                </Select>
              ) : (
                <Input id={id("cond-equals")} disabled={disabled} value={String(field.visible_if.equals)}
                  onChange={(e) => onChange({ visible_if: { field: field.visible_if!.field, equals: e.target.value } })} />
              )}
            </Field>
          </div>
        )}
      </div>

      <p className="text-xs text-muted-foreground sm:col-span-2">
        Internal key: <code>{field.key}</code>. It stays the same when you rename the label, so existing answers keep matching.
      </p>
    </div>
  );
}
