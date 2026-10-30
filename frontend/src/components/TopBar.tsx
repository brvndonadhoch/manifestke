import { useQueryClient } from "@tanstack/react-query";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, LogOut, Menu, Moon, Search, ShieldCheck, Sun } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { post } from "@/lib/api";
import { useMe, useOrgs } from "@/lib/queries";
import type { SidebarTheme } from "@/lib/theme";

const initials = (name: string) =>
  name.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "?";

const itemClass =
  "flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-muted";

export default function TopBar({ theme, setTheme, onMenu }: {
  theme: SidebarTheme;
  setTheme: (t: SidebarTheme) => void;
  onMenu: () => void;
}) {
  const { data: me } = useMe();
  const { data: orgs } = useOrgs();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [q, setQ] = useState("");

  const label = me?.full_name || me?.email || "";
  const org = orgs?.[0];

  function search(e: FormEvent) {
    e.preventDefault();
    navigate(q.trim() ? `/events?q=${encodeURIComponent(q.trim())}` : "/events");
  }

  async function logout() {
    try {
      await post("/auth/logout/");
    } finally {
      qc.clear();
      navigate("/login", { replace: true });
    }
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur sm:px-6">
      <button type="button" onClick={onMenu} aria-label="Open menu"
        className="rounded-lg p-2 text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden">
        <Menu className="h-5 w-5" aria-hidden="true" />
      </button>

      <form onSubmit={search} role="search" className="relative w-full max-w-md">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search events"
          placeholder="Search events"
          className="h-10 w-full rounded-lg border-0 bg-muted pl-9 pr-3 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
      </form>

      <div className="ml-auto">
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button type="button" aria-label="Account menu"
              className="flex items-center gap-3 rounded-lg p-1.5 pr-2 hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground">
                {initials(label)}
              </span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block max-w-[10rem] truncate text-sm font-semibold">{label}</span>
                <span className="block max-w-[10rem] truncate text-xs text-muted-foreground">{org ? `${org.name} · ${org.role}` : " "}</span>
              </span>
              <ChevronDown className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="end" sideOffset={6} className="z-50 min-w-[14rem] rounded-xl border bg-background p-1.5 shadow-lg">
              <DropdownMenu.Item className={itemClass} onSelect={() => navigate("/settings/security")}>
                <ShieldCheck className="h-4 w-4" aria-hidden="true" /> Security
              </DropdownMenu.Item>
              <DropdownMenu.Item className={itemClass} onSelect={() => setTheme(theme === "dark" ? "light" : "dark")}>
                {theme === "dark" ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
                {theme === "dark" ? "Light sidebar" : "Dark sidebar"}
              </DropdownMenu.Item>
              <DropdownMenu.Separator className="my-1 h-px bg-border" />
              <DropdownMenu.Item className={itemClass} onSelect={logout}>
                <LogOut className="h-4 w-4" aria-hidden="true" /> Log out
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </header>
  );
}
