import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useSidebarTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import Sidebar from "./Sidebar";
import TopBar from "./TopBar";

export default function AppShell() {
  const [theme, setTheme] = useSidebarTheme();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]); // close the mobile drawer after navigating

  return (
    <div className="min-h-screen lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-background focus:px-3 focus:py-2">
        Skip to content
      </a>
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 w-64 shrink-0 overflow-y-auto bg-sidebar transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
          theme === "light" && "border-r",
        )}
      >
        <Sidebar theme={theme} />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar theme={theme} setTheme={setTheme} onMenu={() => setOpen(true)} />
        <main id="main" className="flex-1 p-4 sm:p-6">
          <div className="mx-auto max-w-[1280px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
