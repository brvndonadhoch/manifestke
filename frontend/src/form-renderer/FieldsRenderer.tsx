import type { ReactNode } from "react";
import { Input, Select, Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { countryOptions } from "./countries";
import type { FormField, Value, Values } from "./schema";
import { isVisible } from "./validate";

const COUNTRY_OPTIONS = countryOptions();

const AUTOCOMPLETE: Record<string, string> = {
  first_name: "given-name", last_name: "family-name", email: "email", confirmation_email: "email", phone: "tel",
};

interface ControlProps {
  field: FormField;
  value: Value;
  onChange: (value: Value) => void;
  error?: string;
  id: string;
  disabled?: boolean;
}

function Notes({ field, error, id }: { field: FormField; error?: string; id: string }) {
  return (
    <>
      {field.help_text && !error && <p id={`${id}-hint`} className="mt-1 text-xs text-muted-foreground">{field.help_text}</p>}
      {error && <p id={`${id}-error`} role="alert" className="mt-1 text-xs text-destructive">{error}</p>}
    </>
  );
}

const Label = ({ field }: { field: FormField }) => (
  <>
    {field.label}
    {field.required && <span aria-hidden="true" className="text-destructive"> *</span>}
  </>
);

export function FieldControl({ field, value, onChange, error, id, disabled }: ControlProps) {
  const describedBy = [field.help_text && !error ? `${id}-hint` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined;
  const a11y = { id, disabled, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy, "aria-required": field.required || undefined };
  const str = typeof value === "string" ? value : "";
  const r = field.validation ?? {};

  if (field.type === "radio" || field.type === "multiselect") {
    const selected = field.type === "multiselect" ? (Array.isArray(value) ? value : []) : [str];
    return (
      <fieldset aria-describedby={describedBy}>
        <legend className="text-sm font-medium"><Label field={field} /></legend>
        <div className="mt-1.5 space-y-1.5">
          {field.options.map((o, i) => {
            const oid = `${id}-${i}`;
            const checked = selected.includes(o.value);
            return (
              <label key={o.value} htmlFor={oid} className="flex items-center gap-2 text-sm">
                <input
                  id={oid}
                  type={field.type === "radio" ? "radio" : "checkbox"}
                  name={id}
                  disabled={disabled}
                  checked={checked}
                  onChange={() =>
                    field.type === "radio"
                      ? onChange(o.value)
                      : onChange(checked ? selected.filter((v) => v !== o.value) : [...selected, o.value])
                  }
                />
                {o.label}
              </label>
            );
          })}
        </div>
        <Notes field={field} error={error} id={id} />
      </fieldset>
    );
  }

  if (field.type === "checkbox") {
    return (
      <div>
        <label htmlFor={id} className="flex items-start gap-2 text-sm">
          <input {...a11y} type="checkbox" className="mt-0.5" checked={value === true} onChange={(e) => onChange(e.target.checked)} />
          <span><Label field={field} /></span>
        </label>
        <Notes field={field} error={error} id={id} />
      </div>
    );
  }

  let control: ReactNode;
  switch (field.type) {
    case "textarea":
      control = <Textarea {...a11y} value={str} placeholder={field.placeholder} onChange={(e) => onChange(e.target.value)} />;
      break;
    case "select":
      control = (
        <Select {...a11y} value={str} onChange={(e) => onChange(e.target.value)}>
          <option value="">{field.placeholder || "Select"}</option>
          {field.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </Select>
      );
      break;
    case "country":
      control = (
        <Select {...a11y} value={str} autoComplete="country" onChange={(e) => onChange(e.target.value)}>
          <option value="">{field.placeholder || "Select"}</option>
          {COUNTRY_OPTIONS.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
        </Select>
      );
      break;
    case "file":
      control = (
        <input {...a11y} type="file" className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-input file:bg-background file:px-3 file:py-2 file:text-sm"
          accept={r.allowed_extensions?.map((e) => `.${e}`).join(",")}
          onChange={(e) => onChange(e.target.files?.[0] ?? null)} />
      );
      break;
    case "number":
      control = <Input {...a11y} type="number" inputMode="decimal" value={str} min={r.min} max={r.max} placeholder={field.placeholder} onChange={(e) => onChange(e.target.value)} />;
      break;
    case "date":
      control = <Input {...a11y} type="date" value={str} min={r.min_date} max={r.max_date} onChange={(e) => onChange(e.target.value)} />;
      break;
    default:
      control = (
        <Input {...a11y} type={field.type === "email" ? "email" : field.type === "phone" ? "tel" : "text"}
          autoComplete={AUTOCOMPLETE[field.key]} value={str} placeholder={field.placeholder}
          onChange={(e) => onChange(e.target.value)} />
      );
  }

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium"><Label field={field} /></label>
      {control}
      <Notes field={field} error={error} id={id} />
    </div>
  );
}

interface FieldsProps {
  fields: FormField[];
  values: Values;
  onChange: (key: string, value: Value) => void;
  errors?: Record<string, string>;
  idPrefix: string;
  disabled?: boolean;
  className?: string;
}

/** Renders one set of answers (one participant, or the buyer). Used by the builder preview and the public page. */
export function FieldsRenderer({ fields, values, onChange, errors = {}, idPrefix, disabled, className }: FieldsProps) {
  return (
    <div className={cn("space-y-4", className)}>
      {fields.filter((f) => isVisible(f, values)).map((f) => (
        <FieldControl key={f.key} field={f} id={`${idPrefix}-${f.key}`} value={values[f.key]} error={errors[f.key]}
          disabled={disabled} onChange={(v) => onChange(f.key, v)} />
      ))}
    </div>
  );
}
