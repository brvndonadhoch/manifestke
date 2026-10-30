import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Card } from "./misc";

type Tone = "primary" | "success" | "warning" | "accent";

const TONES: Record<Tone, { icon: string; border: string }> = {
  primary: { icon: "bg-primary/10 text-primary", border: "border-l-primary" },
  success: { icon: "bg-success/10 text-success", border: "border-l-success" },
  warning: { icon: "bg-warning/10 text-warning", border: "border-l-warning" },
  accent: { icon: "bg-accent/20 text-accent", border: "border-l-accent" },
};

/** `variant="icon"`: tinted icon tile (dashboards). `variant="border"`: coloured left edge (list pages). */
export function StatCard({ label, value, note, icon: Icon, tone = "primary", variant = "icon", className }: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
  icon?: LucideIcon;
  tone?: Tone;
  variant?: "icon" | "border";
  className?: string;
}) {
  const t = TONES[tone];
  return (
    <Card className={cn("flex items-center gap-4 p-5", variant === "border" && cn("border-l-4", t.border), className)}>
      {variant === "icon" && Icon && (
        <span className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-xl", t.icon)}>
          <Icon className="h-6 w-6" aria-hidden="true" />
        </span>
      )}
      <div className="min-w-0">
        <div className="text-sm text-muted-foreground">{label}</div>
        <div className="text-3xl font-bold leading-tight">{value}</div>
        {note && <div className="mt-0.5 text-xs text-muted-foreground">{note}</div>}
      </div>
    </Card>
  );
}

export function ProgressBar({ value, label, className }: { value: number; label: string; className?: string }) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}
      className={cn("h-2 overflow-hidden rounded-full bg-muted", className)}>
      <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
    </div>
  );
}
