import type { ReactNode } from "react";
import Logo from "./Logo";
import { Card } from "./ui/misc";

export default function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm space-y-4">
        <div className="flex justify-center">
          <Logo className="text-xl" />
        </div>
        <Card className="space-y-4 p-6">
          <h1 className="text-lg font-semibold">{title}</h1>
          {children}
        </Card>
      </div>
    </main>
  );
}
