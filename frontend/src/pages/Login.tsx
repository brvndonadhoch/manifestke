import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import AuthLayout from "@/components/AuthLayout";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { ApiError, formError, post } from "@/lib/api";
import { useMe } from "@/lib/queries";
import type { User } from "@/types";

export default function LoginPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/events";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);

  const login = useMutation({
    mutationFn: () => post<User>("/auth/login/", { email, password, ...(needOtp ? { otp } : {}) }),
    onSuccess: (user) => {
      qc.setQueryData(["me"], user);
      navigate(from, { replace: true });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.data?.otp_required) setNeedOtp(true);
    },
  });

  if (me) return <Navigate to={from} replace />;

  function submit(e: FormEvent) {
    e.preventDefault();
    login.mutate();
  }

  return (
    <AuthLayout title="Log in">
      <form onSubmit={submit} className="space-y-4">
        {login.isError && <Alert>{formError(login.error)}</Alert>}
        <Field label="Email" htmlFor="email">
          <Input id="email" type="email" autoComplete="username" required value={email}
            onChange={(e) => setEmail(e.target.value)} disabled={needOtp} />
        </Field>
        <Field label="Password" htmlFor="password">
          <Input id="password" type="password" autoComplete="current-password" required value={password}
            onChange={(e) => setPassword(e.target.value)} disabled={needOtp} />
        </Field>
        {needOtp && (
          <Field label="Verification code" htmlFor="otp" hint="From your authenticator app.">
            <Input id="otp" inputMode="numeric" autoComplete="one-time-code" maxLength={8} autoFocus required
              value={otp} onChange={(e) => setOtp(e.target.value)} />
          </Field>
        )}
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending ? "Logging in…" : needOtp ? "Verify" : "Log in"}
        </Button>
      </form>
      <div className="flex justify-between text-sm">
        <Link className="text-primary hover:underline" to="/forgot-password">Forgot password?</Link>
        <Link className="text-primary hover:underline" to="/register">Create account</Link>
      </div>
    </AuthLayout>
  );
}
