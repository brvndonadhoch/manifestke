// Form schema types, mirroring backend/events/schema.py. Keep the two in sync.
export type FieldType =
  | "text" | "textarea" | "email" | "phone" | "number" | "date"
  | "select" | "radio" | "checkbox" | "multiselect" | "country" | "file";

export interface FieldOption { value: string; label: string }

export interface FieldRules {
  min_length?: number;
  max_length?: number;
  min?: number;
  max?: number;
  min_date?: string;
  max_date?: string;
  min_selected?: number;
  max_selected?: number;
  max_size_mb?: number;
  allowed_extensions?: string[];
}

export interface VisibleIf { field: string; equals: string | number | boolean }

export interface FormField {
  key: string;
  type: FieldType;
  label: string;
  placeholder: string;
  help_text: string;
  required: boolean;
  system: boolean;
  options: FieldOption[];
  validation: FieldRules;
  visible_if: VisibleIf | null;
}

export type Section = "participant" | "buyer";

export interface FormSchema {
  format: 1;
  participant: FormField[];
  buyer: FormField[];
}

export interface FormPayload {
  name: string;
  current_version: number;
  schema: FormSchema;
  updated_at: string;
  updated_by: string | null;
}

export type Value = string | boolean | string[] | File | null | undefined;
export type Values = Record<string, Value>;

export const FIELD_TYPES: { type: FieldType; label: string }[] = [
  { type: "text", label: "Short text" },
  { type: "textarea", label: "Long text" },
  { type: "email", label: "Email" },
  { type: "phone", label: "Phone number" },
  { type: "number", label: "Number" },
  { type: "date", label: "Date" },
  { type: "select", label: "Dropdown" },
  { type: "radio", label: "Single choice (radio)" },
  { type: "checkbox", label: "Checkbox" },
  { type: "multiselect", label: "Multiple choice" },
  { type: "country", label: "Country" },
  { type: "file", label: "File upload" },
];

export const CHOICE_TYPES: FieldType[] = ["select", "radio", "multiselect"];
