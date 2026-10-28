import {
  DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import {
  AlignLeft, Calendar, CheckSquare, ChevronDown, ChevronUp, CircleDot, Globe, GripVertical, Hash, List, ListChecks,
  Mail, Paperclip, Phone, Plus, Type, X, type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/misc";
import { Switch } from "@/components/ui/switch";
import { FIELD_TYPES, type FieldType, type FormField, type Section } from "@/form-renderer/schema";
import { cn } from "@/lib/utils";
import FieldSettings from "./FieldSettings";

const ICONS: Record<FieldType, LucideIcon> = {
  text: Type, textarea: AlignLeft, email: Mail, phone: Phone, number: Hash, date: Calendar, select: List,
  radio: CircleDot, checkbox: CheckSquare, multiselect: ListChecks, country: Globe, file: Paperclip,
};
const TYPE_LABEL = Object.fromEntries(FIELD_TYPES.map((t) => [t.type, t.label])) as Record<FieldType, string>;

interface RowProps {
  section: Section;
  field: FormField;
  earlier: FormField[];
  open: boolean;
  disabled: boolean;
  onToggle: () => void;
  onUpdate: (patch: Partial<FormField>) => void;
  onRemove: () => void;
}

function FieldRow({ section, field, earlier, open, disabled, onToggle, onUpdate, onRemove }: RowProps) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: field.key, disabled,
  });
  const Icon = ICONS[field.type];
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("border-b bg-background last:border-0", isDragging && "relative z-10 shadow-lg")}>
      <div className="flex items-center gap-2 px-3 py-2">
        <button type="button" disabled={disabled} aria-label={`Reorder ${field.label}`}
          className="cursor-grab touch-none rounded p-1 text-muted-foreground hover:bg-muted disabled:cursor-default disabled:opacity-40"
          {...attributes} {...listeners}>
          <GripVertical className="h-4 w-4" aria-hidden="true" />
        </button>
        <button type="button" aria-expanded={open} onClick={onToggle}
          className="flex min-w-0 flex-1 items-center gap-2 rounded px-1 py-1 text-left text-sm hover:bg-muted">
          <Icon className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span className="truncate font-medium">{field.label || "(no label)"}</span>
          <span className="hidden shrink-0 text-xs text-muted-foreground sm:inline">{TYPE_LABEL[field.type]}</span>
          {field.visible_if && <span className="shrink-0 rounded bg-muted px-1.5 text-[10px] uppercase">conditional</span>}
          {open ? <ChevronUp className="ml-auto h-4 w-4 shrink-0" aria-hidden="true" /> : <ChevronDown className="ml-auto h-4 w-4 shrink-0" aria-hidden="true" />}
        </button>
        <Switch checked={field.required} disabled={disabled} label={`Required: ${field.label}`}
          onChange={(required) => onUpdate({ required })} />
        <Button size="icon" variant="ghost" disabled={disabled} aria-label={`Delete ${field.label}`} onClick={onRemove}>
          <X className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
      {open && (
        <FieldSettings idPrefix={`${section}-${field.key}`} field={field} earlier={earlier} disabled={disabled}
          onChange={onUpdate} />
      )}
    </li>
  );
}

interface Props {
  section: Section;
  title: string;
  description: string;
  fields: FormField[];
  disabled: boolean;
  onAdd: (type: FieldType) => string;
  onUpdate: (key: string, patch: Partial<FormField>) => void;
  onRemove: (key: string) => void;
  onMove: (from: number, to: number) => void;
}

export default function SectionEditor({ section, title, description, fields, disabled, onAdd, onUpdate, onRemove, onMove }: Props) {
  const [openKey, setOpenKey] = useState<string | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  function onDragEnd(e: DragEndEvent) {
    const { active, over } = e;
    if (!over || active.id === over.id) return;
    const from = fields.findIndex((f) => f.key === active.id);
    const to = fields.findIndex((f) => f.key === over.id);
    if (from >= 0 && to >= 0) onMove(from, to);
  }

  return (
    <Card>
      <CardHeader title={title} description={description} />
      <div className="flex justify-end px-4 pt-3">
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <Button variant="outline" size="sm" disabled={disabled || fields.length >= 60}>
              <Plus className="h-4 w-4" aria-hidden="true" /> Add a field
            </Button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="end" sideOffset={4}
              className="z-50 min-w-[14rem] rounded-md border bg-background p-1 shadow-md">
              {FIELD_TYPES.map((t) => {
                const Icon = ICONS[t.type];
                return (
                  <DropdownMenu.Item key={t.type} onSelect={() => setOpenKey(onAdd(t.type))}
                    className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-primary/10">
                    <Icon className="h-4 w-4 text-muted-foreground" aria-hidden="true" /> {t.label}
                  </DropdownMenu.Item>
                );
              })}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>

      <div className="mt-2 flex items-center justify-between border-y bg-muted/40 px-4 py-1.5 text-xs uppercase text-muted-foreground">
        <span>Field name</span><span className="pr-12">Required</span>
      </div>

      {fields.length === 0 ? (
        <p className="p-6 text-center text-sm text-muted-foreground">No fields yet. Add one above.</p>
      ) : (
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          <SortableContext items={fields.map((f) => f.key)} strategy={verticalListSortingStrategy}>
            <ul>
              {fields.map((f, i) => (
                <FieldRow key={f.key} section={section} field={f} earlier={fields.slice(0, i)} disabled={disabled}
                  open={openKey === f.key} onToggle={() => setOpenKey(openKey === f.key ? null : f.key)}
                  onUpdate={(patch) => onUpdate(f.key, patch)} onRemove={() => onRemove(f.key)} />
              ))}
            </ul>
          </SortableContext>
        </DndContext>
      )}
    </Card>
  );
}
