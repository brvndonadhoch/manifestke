import { Link } from "react-router-dom";
import { Card } from "@/components/ui/misc";

export function Placeholder({ title, note }: { title: string; note: string }) {
  return (
    <Card className="p-6">
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">{note}</p>
    </Card>
  );
}

export function NotFound() {
  return (
    <main className="p-10 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <Link className="mt-3 inline-block text-primary hover:underline" to="/events">Back to events</Link>
    </main>
  );
}
