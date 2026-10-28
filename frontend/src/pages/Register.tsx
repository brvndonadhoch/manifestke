import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthLayout from "@/components/AuthLayout";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Alert } from "@/components/ui/misc";
import { fieldErrors, formError, post } from "@/lib/api";
import type { User } from "@/types";

export default function RegisterPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [v, setV] = useState({ full_name: "", organization_name: "", email: "", password: "" });
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });

  const register = useMutation({
    mutationFn: () => post<User>("/auth/register/", v),
    onSuccess: (user) => {
      qc.setQueryData(["me"], user);
      navigate("/events", { replace: true });
    },
  });
  const errs = fieldErrors(register.error);

  function submit(e: FormEvent) {
    e.preventDefault();
    register.mutate();
  }

  return (
    <AuthLayout title="Create your account">
      <form onSubmit={submit} className="space-y-4">
        {register.isError && formError(register.error) && <Alert>{formError(register.error)}</Alert>}
        <Field label="Your name" htmlFor="full_name" error={errs.full_name}>
          <Input id="full_name" autoComplete="name" value={v.full_name} onChange={set("full_name")} />
        </Field>
        <Field label="Organization" htmlFor="organization_name" error={errs.organization_name} required>
          <Input id="organization_name" required value={v.organization_name} onChange={set("organization_name")} />
        </Field>
        <Field label="Email" htmlFor="email" error={errs.email} required>
          <Input id="email" type="email" autoComplete="username" required value={v.email} onChange={set("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errs.password ?? errs.non_field_errors}
          hint="At least 10 characters." required>
          <Input id="password" type="password" autoComplete="new-password" required value={v.password}
            onChange={set("password")} />
        </Field>
        <Button type="submit" className="w-full" disabled={register.isPending}>
          {register.isPending ? "Creating…" : "Create account"}
        </Button>
      </form>
      <p className="text-sm">
        Already registered? <Link className="text-primary hover:underline" to="/login">Log in</Link>
      </p>
    </AuthLayout>
  );
}
