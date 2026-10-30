import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import PageHeader from "@/components/PageHeader";
import { Alert, Card, CardHeader } from "@/components/ui/misc";
import { formError, post } from "@/lib/api";
import { useMe } from "@/lib/queries";
import type { User } from "@/types";

export default function SecurityPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [setup, setSetup] = useState<{ secret: string; otp_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");

  const done = (user: User) => {
    qc.setQueryData(["me"], user);
    setSetup(null);
    setCode("");
    setPassword("");
  };
  const start = useMutation({
    mutationFn: () => post<{ secret: string; otp_uri: string }>("/auth/2fa/setup/"),
    onSuccess: setSetup,
  });
  const enable = useMutation({ mutationFn: () => post<User>("/auth/2fa/enable/", { code }), onSuccess: done });
  const disable = useMutation({ mutationFn: () => post<User>("/auth/2fa/disable/", { password, code }), onSuccess: done });

  return (
    <div className="mx-auto max-w-xl space-y-5">
      <PageHeader title="Security" subtitle="Protect your account." />
      <Card>
        <CardHeader
          title="Two-factor authentication"
          description="Protect your account with a code from an authenticator app."
        />
        <div className="space-y-4 p-5">
          {me?.otp_enabled ? (
            <>
              <Alert tone="info">Two-factor authentication is on.</Alert>
              {disable.isError && <Alert>{formError(disable.error)}</Alert>}
              <Field label="Password" htmlFor="pw">
                <Input id="pw" type="password" autoComplete="current-password" value={password}
                  onChange={(e) => setPassword(e.target.value)} />
              </Field>
              <Field label="Current code" htmlFor="code">
                <Input id="code" inputMode="numeric" maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} />
              </Field>
              <Button variant="destructive" disabled={disable.isPending || !password || !code}
                onClick={() => disable.mutate()}>
                Turn off
              </Button>
            </>
          ) : setup ? (
            <>
              <p className="text-sm">
                In your authenticator app choose “enter a setup key” and add this key, then type the 6-digit code it shows.
              </p>
              <code className="block break-all rounded bg-muted p-3 text-sm" data-testid="secret">{setup.secret}</code>
              {enable.isError && <Alert>{formError(enable.error)}</Alert>}
              <Field label="Code from the app" htmlFor="code">
                <Input id="code" inputMode="numeric" maxLength={8} autoFocus value={code}
                  onChange={(e) => setCode(e.target.value)} />
              </Field>
              <Button disabled={enable.isPending || !code} onClick={() => enable.mutate()}>Confirm and turn on</Button>
            </>
          ) : (
            <>
              {start.isError && <Alert>{formError(start.error)}</Alert>}
              <Button onClick={() => start.mutate()} disabled={start.isPending}>Set up two-factor</Button>
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
