import { CHOICE_TYPES, type FieldType, type FormField, type FormSchema, type Section } from "@/form-renderer/schema";
import { slugify } from "@/lib/utils";

const DEFAULT_LABEL: Record<FieldType, string> = {
  text: "Text field", textarea: "Long text", email: "Email", phone: "Phone number", number: "Number",
  date: "Date", select: "Dropdown", radio: "Single choice", checkbox: "Checkbox", multiselect: "Multiple choice",
  country: "Country", file: "File upload",
};

function arrayMove<T>(items: T[], from: number, to: number): T[] {
  const next = items.slice();
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

/** Stable machine key. Never derived from the label, so renaming a label cannot orphan answers. */
export function newKey(): string {
  return `f_${crypto.randomUUID().replace(/-/g, "").slice(0, 12)}`;
}

export function uniqueOptionValue(label: string, taken: string[]): string {
  const base = slugify(label).slice(0, 40) || "option";
  let value = base;
  let n = 2;
  while (taken.includes(value)) value = `${base}-${n++}`;
  return value;
}

export function makeField(type: FieldType): FormField {
  const field: FormField = {
    key: newKey(), type, label: DEFAULT_LABEL[type], placeholder: "", help_text: "", required: false,
    system: false, options: [], validation: {}, visible_if: null,
  };
  if (CHOICE_TYPES.includes(type)) {
    field.options = [
      { value: "option-1", label: "Option 1" },
      { value: "option-2", label: "Option 2" },
    ];
  }
  return field;
}

/** Conditions may only reference fields above; clear any that no longer do. Returns the affected labels. */
export function sanitizeConditions(fields: FormField[]): { fields: FormField[]; cleared: string[] } {
  const cleared: string[] = [];
  const above = new Set<string>();
  const out = fields.map((f) => {
    let next = f;
    if (f.visible_if && !above.has(f.visible_if.field)) {
      cleared.push(f.label);
      next = { ...f, visible_if: null };
    }
    above.add(f.key);
    return next;
  });
  return { fields: out, cleared };
}

function withSection(schema: FormSchema, section: Section, fields: FormField[]): FormSchema {
  return { ...schema, [section]: fields };
}

export function addField(schema: FormSchema, section: Section, type: FieldType) {
  const field = makeField(type);
  return { schema: withSection(schema, section, [...schema[section], field]), key: field.key };
}

export function updateField(schema: FormSchema, section: Section, key: string, patch: Partial<FormField>): FormSchema {
  return withSection(schema, section, schema[section].map((f) => (f.key === key ? { ...f, ...patch } : f)));
}

export function removeField(schema: FormSchema, section: Section, key: string) {
  const { fields, cleared } = sanitizeConditions(schema[section].filter((f) => f.key !== key));
  return { schema: withSection(schema, section, fields), cleared };
}

export function moveField(schema: FormSchema, section: Section, from: number, to: number) {
  const { fields, cleared } = sanitizeConditions(arrayMove(schema[section], from, to));
  return { schema: withSection(schema, section, fields), cleared };
}
