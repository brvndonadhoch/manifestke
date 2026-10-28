import { useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldCheck } from "lucide-react";
import { Link, Outlet, useNavigate } from "react-router-dom";
import { post } from "@/lib/api";
import { useMe } from "@/lib/queries";
import { cn } from "@/lib/utils";
import Logo from "./Logo";
import { Button, buttonVariants } from "./ui/button";

export default function AppShell() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();

  async function logout() {
    try {
      await post("/auth/logout/");
    } finally {
      qc.clear();
      navigate("/login", { replace: true });
    }
  }

  return (
    <div className="min-h-screen">
      <header className="bg-primary text-primary-foreground">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center justify-between px-4">
          <Link to="/events" aria-label="Manifest.KE home">
            <Logo inverted />
          </Link>
          <nav aria-label="Account" className="flex items-center gap-1 text-sm">
            <span className="mr-2 hidden sm:inline">{me?.full_name || me?.email}</span>
            <Link
              to="/settings/security"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "text-primary-foreground hover:bg-white/15")}
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" /> Security
            </Link>
            <Button variant="ghost" size="sm" className="text-primary-foreground hover:bg-white/15" onClick={logout}>
              <LogOut className="h-4 w-4" aria-hidden="true" /> Log out
            </Button>
          </nav>
        </div>
      </header>
      <Outlet />
    </div>
  );
}
