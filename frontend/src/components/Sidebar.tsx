import { BarChart3, CalendarDays, LayoutDashboard, ListChecks, PlusCircle, Settings2, ShieldCheck, Users, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink, useMatch } from "react-router-dom";
import { useEventOptional } from "@/lib/queries";
import type { SidebarTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import Logo from "./Logo";

function Item({ to, icon: Icon, end, children }: { to: string; icon: LucideIcon; end?: boolean; children: ReactNode }) {
  return (
    <li>
      <NavLink
        to={to}
        end={end}
        className={({ isActive }) =>
          cn(
            "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            isActive ? "bg-primary text-primary-foreground shadow-sm" : "text-sidebar-fg/80 hover:bg-sidebar-hover/10 hover:text-sidebar-fg",
          )
        }
      >
        <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
        <span className="truncate">{children}</span>
      </NavLink>
    </li>
  );
}

function Soon({ children }: { children: string }) {
  return (
    <li aria-disabled="true" className="flex items-center justify-between px-3 py-2 text-sm text-sidebar-muted">
      <span className="truncate">{children}</span>
      <span className="ml-2 shrink-0 text-[10px] font-semibold uppercase tracking-wide">Soon</span>
    </li>
  );
}

function Section({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="mt-6 first:mt-0">
      <div className="mb-2 truncate px-3 text-xs font-semibold uppercase tracking-wider text-sidebar-muted">{label}</div>
      <ul className="space-y-1">{children}</ul>
    </div>
  );
}

export default function Sidebar({ theme }: { theme: SidebarTheme }) {
  const match = useMatch("/events/:id/*");
  const raw = match?.params.id;
  const eventId = raw && /^\d+$/.test(raw) ? Number(raw) : null; // "new" is not an event
  const { data: event } = useEventOptional(eventId);

  return (
    <div className="flex h-full flex-col px-4 py-5">
      <Link to="/" aria-label="Manifest.KE home" className="mb-8 px-2">
        <Logo inverted={theme === "dark"} className={theme === "dark" ? "text-white" : "text-foreground"} />
      </Link>
      <nav aria-label="Main" className="flex-1">
        <Section label="Menu">
          <Item to="/" end icon={LayoutDashboard}>Dashboard</Item>
          <Item to="/events" end icon={CalendarDays}>Events</Item>
          <Item to="/events/new" icon={PlusCircle}>New event</Item>
        </Section>

        {eventId !== null && (
          <Section label={event?.name ?? "Event"}>
            <Item to={`/events/${eventId}/dashboard`} icon={BarChart3}>Overview</Item>
            <Item to={`/events/${eventId}/data`} icon={Settings2}>Event data</Item>
            <Item to={`/events/${eventId}/forms`} icon={ListChecks}>Forms</Item>
            <Item to={`/events/${eventId}/participants`} icon={Users}>Participants</Item>
            <Soon>Pricing and sales</Soon>
            <Soon>Ticket visuals</Soon>
            <Soon>Communicate</Soon>
            <Soon>Ticketing options</Soon>
          </Section>
        )}

        <Section label="Account">
          <Item to="/settings/security" icon={ShieldCheck}>Security</Item>
        </Section>
      </nav>
    </div>
  );
}
