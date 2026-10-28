import { cn } from "@/lib/utils";

/** The Manifest.KE wordmark. `inverted` is for use on the blue header. */
export default function Logo({ inverted = false, className }: { inverted?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-bold tracking-tight", className)}>
      <svg viewBox="0 0 64 64" className="h-7 w-7" aria-hidden="true">
        <rect width="64" height="64" rx="14" fill={inverted ? "#ffffff" : "#0b2fd1"} />
        <path d="M14 46V18h6l12 17 12-17h6v28h-6V28L32 44 20 28v18z" fill={inverted ? "#0b2fd1" : "#ffffff"} />
      </svg>
      <span className="text-lg">
        Manifest<span className={inverted ? "text-yellow-300" : "text-primary"}>.KE</span>
      </span>
    </span>
  );
}
