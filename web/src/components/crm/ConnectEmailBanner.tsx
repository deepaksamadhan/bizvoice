"use client";

import { useCallback, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { X } from "lucide-react";
import { ApiError } from "@/lib/api/client";
import {
  getGoogleAuthUrl,
  getGoogleStatus,
  syncGoogle,
} from "@/lib/api/google";
import { useAuth } from "@/lib/auth/AuthProvider";

const DISMISS_KEY = "bizvoice.connectEmailBanner.dismissed";

function GmailMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className={className}
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        fill="#EA4335"
        d="M12 13.2 2.4 6.2V18c0 1 .8 1.8 1.8 1.8h4.2V12l3.6 2.7z"
      />
      <path
        fill="#34A853"
        d="M21.6 6.2 12 13.2l3.6 1.5V19.8h4.2c1 0 1.8-.8 1.8-1.8V6.2z"
      />
      <path
        fill="#FBBC04"
        d="M21.6 6.2H16.8L12 9.9 7.2 6.2H2.4L12 13.2z"
      />
      <path fill="#C5221F" d="M2.4 6.2 12 13.2 7.2 6.2z" />
      <path
        fill="#4285F4"
        d="M21.6 6.2 12 13.2l9.6-7z"
        opacity=".35"
      />
    </svg>
  );
}

type Props = {
  className?: string;
  surface?: "companies" | "contacts";
};

export function ConnectEmailBanner({
  className = "",
  surface = "companies",
}: Props) {
  const { ready, tenantId } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [visible, setVisible] = useState(false);
  const [configured, setConfigured] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (
      typeof window !== "undefined" &&
      localStorage.getItem(DISMISS_KEY) === "1"
    ) {
      setVisible(false);
      return;
    }
    try {
      const status = await getGoogleStatus();
      setConfigured(Boolean(status?.configured));
      setVisible(!status?.connected);
    } catch {
      // Still show the CTA; connect will surface a clear error.
      setConfigured(true);
      setVisible(true);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void refresh();
  }, [ready, tenantId, refresh]);

  useEffect(() => {
    const g = searchParams.get("google");
    if (!g) return;
    if (g === "connected") {
      setNotice(
        "Gmail connected. Syncing contacts into BizVoice…",
      );
      setVisible(false);
      void (async () => {
        try {
          await syncGoogle({ calendar: true, contacts: true });
          setNotice("Gmail connected. Contacts and calendar synced.");
        } catch (err) {
          setNotice(null);
          setError(
            err instanceof ApiError
              ? err.message
              : "Connected, but sync failed. Try again from Integrations.",
          );
        } finally {
          const qs = new URLSearchParams(searchParams.toString());
          qs.delete("google");
          qs.delete("reason");
          const next = qs.toString()
            ? `${pathname}?${qs}`
            : pathname;
          router.replace(next);
        }
      })();
    } else if (g === "error") {
      setError(
        `Could not connect Gmail: ${searchParams.get("reason") || "unknown"}`,
      );
    }
  }, [searchParams, pathname, router]);

  function dismiss() {
    try {
      localStorage.setItem(DISMISS_KEY, "1");
    } catch {
      /* ignore */
    }
    setVisible(false);
  }

  async function onConnect() {
    setBusy(true);
    setError(null);
    try {
      if (!configured) {
        router.push("/app/integrations");
        return;
      }
      const clean = new URLSearchParams(searchParams.toString());
      clean.delete("google");
      clean.delete("reason");
      const returnTo =
        pathname + (clean.toString() ? `?${clean.toString()}` : "");
      const { url } = await getGoogleAuthUrl({
        sync_calendar: true,
        sync_contacts: true,
        return_to: returnTo.startsWith("/app/")
          ? returnTo
          : `/app/${surface}`,
      });
      window.location.assign(url);
    } catch (err) {
      setBusy(false);
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not start Gmail connection",
      );
    }
  }

  if (!visible && !notice && !error) return null;

  return (
    <aside
      className={`relative overflow-hidden rounded-[10px] border border-line bg-white p-5 shadow-[var(--shadow-sm)] ${className}`}
      data-surface={surface}
    >
      {visible ? (
        <button
          type="button"
          aria-label="Dismiss"
          onClick={dismiss}
          className="absolute right-3 top-3 inline-flex h-7 w-7 items-center justify-center rounded-[6px] text-text-soft hover:bg-bg-muted hover:text-text"
        >
          <X className="h-4 w-4" />
        </button>
      ) : null}

      {error ? (
        <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="mb-3 rounded-[6px] border border-line bg-bg-muted px-3 py-2 text-sm text-text-muted">
          {notice}
        </p>
      ) : null}

      {visible ? (
        <>
          <h2 className="pr-8 text-[15px] font-semibold leading-snug text-text">
            Connect your email to sync all your contacts and conversations in
            one place
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-text-muted">
            BizVoice uses this connection to organize communication history and
            enrich profiles with accurate job titles, locations, and more.
          </p>
          <div className="mt-4">
            <button
              type="button"
              disabled={busy}
              onClick={() => void onConnect()}
              className="inline-flex h-9 items-center gap-2 rounded-full border border-line-strong bg-white px-3.5 text-sm font-medium text-text transition hover:bg-bg-muted disabled:opacity-50"
            >
              <GmailMark className="h-4 w-4" />
              {busy ? "Connecting…" : "Connect Gmail"}
            </button>
          </div>
        </>
      ) : null}
    </aside>
  );
}
