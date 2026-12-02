"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth/AuthProvider";
import { getAccessToken } from "@/lib/auth/session";

/**
 * Blocks `/app/*` until a session exists.
 * Always keeps `{children}` in the React tree (CSS-hidden while gated) so
 * Cache Components can validate Instant Navigation on page segments.
 * Avoid usePathname() here — it suspends and would replace this whole subtree
 * if the nearest Suspense fallback omitted children.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const { ready, user } = useAuth();
  const router = useRouter();
  const [gate, setGate] = useState<"loading" | "redirect" | "ok">("loading");

  useEffect(() => {
    if (!ready) {
      setGate("loading");
      return;
    }
    if (!getAccessToken() || !user) {
      setGate("redirect");
      const next = encodeURIComponent(
        `${window.location.pathname}${window.location.search}` || "/app",
      );
      router.replace(`/login?next=${next}`);
      return;
    }
    setGate("ok");
  }, [ready, user, router]);

  const blocked = gate !== "ok";

  return (
    <div className="contents">
      {blocked ? (
        <div className="app-canvas flex min-h-screen items-center justify-center text-sm font-semibold text-text-muted">
          {gate === "redirect" ? "Redirecting to login…" : "Loading session…"}
        </div>
      ) : null}
      <div
        className={blocked ? "hidden" : "h-dvh max-h-dvh overflow-hidden"}
        aria-hidden={blocked || undefined}
      >
        {children}
      </div>
    </div>
  );
}
