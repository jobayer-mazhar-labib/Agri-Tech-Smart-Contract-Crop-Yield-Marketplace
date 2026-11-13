"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { Alert, Button, Field, Input } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { user, login } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Already logged in? Go straight to the right home page.
  useEffect(() => {
    if (user) router.replace(homeFor(user));
  }, [user, router]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      router.replace(homeFor(await login(username.trim(), password)));
    } catch (caught) {
      const apiError = caught as ApiError;
      setError(apiError.status === 401 ? "Wrong username or password." : apiError.message);
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Log in" subtitle="For buyers and administrators.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error && <Alert>{error}</Alert>}
        <Field label="Username">
          <Input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus />
        </Field>
        <Field label="Password">
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" busy={busy} className="w-full">
          Log in
        </Button>
      </form>
      <p className="mt-6 text-sm text-stone-600">
        New buyer?{" "}
        <Link href="/register" className="font-semibold text-leaf-700 underline">
          Create an account
        </Link>
      </p>
    </AuthCard>
  );
}
