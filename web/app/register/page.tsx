"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { Alert, Button, Field, Input } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";

const EMPTY = { username: "", full_name: "", organization: "", phone: "", password: "", confirm: "" };

export default function RegisterPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof EMPTY) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: event.target.value });

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const problems: Record<string, string> = {};
    if (form.username.trim().length < 3) problems.username = "At least 3 characters.";
    if (!form.full_name.trim()) problems.full_name = "Enter your name.";
    if (form.password.length < 8) problems.password = "At least 8 characters.";
    if (form.password !== form.confirm) problems.confirm = "Passwords do not match.";
    setErrors(problems);
    if (Object.keys(problems).length) return;

    setBusy(true);
    try {
      await api("/auth/register/", {
        method: "POST",
        auth: false,
        body: {
          username: form.username.trim(), password: form.password, role: "buyer",
          full_name: form.full_name.trim(), organization: form.organization.trim(), phone: form.phone.trim(),
        },
      });
      router.replace(homeFor(await login(form.username.trim(), form.password)));
    } catch (caught) {
      const apiError = caught as ApiError;
      // Put the server's field messages next to the matching fields.
      const fromServer: Record<string, string> = {};
      for (const [field, messages] of Object.entries(apiError.details ?? {})) fromServer[field] = messages.join(" ");
      setErrors(Object.keys(fromServer).length ? fromServer : { form: apiError.message });
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Create a buyer account" subtitle="Field agents register in the mobile app.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {errors.form && <Alert>{errors.form}</Alert>}
        <Field label="Username" error={errors.username}>
          <Input autoComplete="username" value={form.username} onChange={set("username")} />
        </Field>
        <Field label="Full name" error={errors.full_name}>
          <Input autoComplete="name" value={form.full_name} onChange={set("full_name")} />
        </Field>
        <Field label="Company (optional)" error={errors.organization}>
          <Input autoComplete="organization" value={form.organization} onChange={set("organization")} />
        </Field>
        <Field label="Phone (optional)" error={errors.phone}>
          <Input type="tel" autoComplete="tel" value={form.phone} onChange={set("phone")} />
        </Field>
        <Field label="Password" error={errors.password} hint="At least 8 characters, not only numbers.">
          <Input type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />
        </Field>
        <Field label="Repeat password" error={errors.confirm}>
          <Input type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />
        </Field>
        <Button type="submit" busy={busy} className="w-full">
          Create account
        </Button>
      </form>
      <p className="mt-6 text-sm text-stone-600">
        Already registered?{" "}
        <Link href="/login" className="font-semibold text-leaf-700 underline">
          Log in
        </Link>
      </p>
    </AuthCard>
  );
}
