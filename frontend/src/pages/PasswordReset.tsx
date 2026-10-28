import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AuthLayout from "@/components/AuthLayout";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { fieldErrors, formError, post } from "@/lib/api";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const m = useMutation({ mutationFn: () => post("/auth/password-reset/", { email }) });
  return (
    <AuthLayout title="Reset your password">
      {m.isSuccess ? (
        <Alert tone="info">If an account exists for that address, we have sent a reset link.</Alert>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            m.mutate();
          }}
        >
          {m.isError && <Alert>{formError(m.error)}</Alert>}
          <Field label="Email" htmlFor="email">
            <Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button type="submit" className="w-full" disabled={m.isPending}>Send reset link</Button>
        </form>
      )}
      <Link className="text-sm text-primary hover:underline" to="/login">Back to log in</Link>
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const m = useMutation({
    mutationFn: () =>
      post("/auth/password-reset/confirm/", { uid: params.get("uid"), token: params.get("token"), password }),
    onSuccess: () => navigate("/login", { replace: true }),
  });
  const errs = fieldErrors(m.error);
  return (
    <AuthLayout title="Choose a new password">
      <form
        className="space-y-4"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        {m.isError && formError(m.error) && <Alert>{formError(m.error)}</Alert>}
        <Field label="New password" htmlFor="password" error={errs.password} hint="At least 10 characters.">
          <Input id="password" type="password" autoComplete="new-password" required value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" className="w-full" disabled={m.isPending}>Set password</Button>
      </form>
    </AuthLayout>
  );
}
