"use client";

import { useState } from "react";
import { Alert, Button, Card, Field, Input, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import type { User } from "@/lib/types";

export default function ProfilePage() {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({
    full_name: user?.full_name ?? "", email: user?.email ?? "",
    phone: user?.phone ?? "", organization: user?.organization ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  if (!user) return null;

  const set = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) => {
    setForm({ ...form, [key]: event.target.value });
    setSaved(false);
  };

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (form.email && !/^\S+@\S+\.\S+$/.test(form.email)) {
      setErrors({ email: "Enter a valid email address." });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      setUser(await api<User>("/auth/me/", { method: "PATCH", body: form }));
      setSaved(true);
    } catch (caught) {
      const apiError = caught as ApiError;
      const fromServer: Record<string, string> = {};
      for (const [field, messages] of Object.entries(apiError.details ?? {})) fromServer[field] = messages.join(" ");
      setErrors(Object.keys(fromServer).length ? fromServer : { form: apiError.message });
    }
    setBusy(false);
  }

  return (
    <>
      <PageHeader title="Profile" subtitle="Your account details." />
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <Card className="h-fit p-5 text-sm">
          <dl className="space-y-3">
            <div><dt className="text-xs text-stone-500">Username</dt><dd className="font-medium">{user.username}</dd></div>
            <div><dt className="text-xs text-stone-500">Role</dt><dd className="font-medium capitalize">{user.role === "admin" ? "Administrator" : user.role}</dd></div>
            <div><dt className="text-xs text-stone-500">Member since</dt><dd className="font-medium">{formatDate(user.date_joined)}</dd></div>
          </dl>
          <p className="mt-4 text-xs text-stone-500">Username and role cannot be changed here.</p>
        </Card>
        <Card className="p-5">
          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            {errors.form && <Alert>{errors.form}</Alert>}
            {saved && <Alert tone="success">Profile saved.</Alert>}
            <Field label="Full name" error={errors.full_name}><Input value={form.full_name} onChange={set("full_name")} maxLength={150} /></Field>
            <Field label="Email" error={errors.email}><Input type="email" value={form.email} onChange={set("email")} /></Field>
            <Field label="Phone" error={errors.phone}><Input type="tel" value={form.phone} onChange={set("phone")} maxLength={20} /></Field>
            <Field label="Company" error={errors.organization}><Input value={form.organization} onChange={set("organization")} maxLength={150} /></Field>
            <Button type="submit" busy={busy}>Save changes</Button>
          </form>
        </Card>
      </div>
    </>
  );
}
