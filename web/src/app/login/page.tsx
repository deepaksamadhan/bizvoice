"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { BrandMark } from "@/components/BrandMark";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import { useAuth } from "@/lib/auth/AuthProvider";
import { getAccessToken } from "@/lib/auth/session";

function LoginForm() {
  const { login, ready, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const nextPath = searchParams.get("next") || "/app";

  useEffect(() => {
    if (ready && getAccessToken() && user) {
      router.replace(nextPath.startsWith("/") ? nextPath : "/app");
    }
  }, [ready, user, router, nextPath]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      await login(email.trim(), password);
      router.replace(nextPath.startsWith("/") ? nextPath : "/app");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message || "Login failed");
      } else {
        setError("Login failed");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="app-canvas relative flex min-h-screen items-center justify-center px-4">
      <div
        className="w-full max-w-md border border-line bg-bg-card p-8 shadow-[var(--shadow)]"
        style={{ borderRadius: "var(--radius-md)" }}
      >
        <div className="mb-8 flex items-center gap-3">
          <BrandMark />
          <div>
            <div className="display text-xl font-medium tracking-tight">BizVoice</div>
            <div className="text-[11px] text-text-soft">Console sign in</div>
          </div>
        </div>

        <form onSubmit={onSubmit} className="space-y-4">
          <label className="block text-sm font-medium text-text">
            Email
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1.5 h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm outline-none focus:border-line-strong"
            />
          </label>
          <label className="block text-sm font-medium text-text">
            Password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1.5 h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm outline-none focus:border-line-strong"
            />
          </label>

          {error ? (
            <p className="rounded-[6px] bg-alert-soft px-3 py-2 text-sm text-alert">
              {error}
            </p>
          ) : null}

          <Button type="submit" disabled={pending} className="h-9 w-full">
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>

        <p className="mt-6 text-center text-xs text-text-soft">
          <Link href="/" className="text-info hover:underline">
            Back to landing
          </Link>
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="app-canvas flex min-h-screen items-center justify-center text-sm text-text-muted">
          Loading…
        </div>
      }
    >
      <LoginForm />
    </Suspense>
  );
}
