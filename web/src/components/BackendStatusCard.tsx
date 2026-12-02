"use client";

import { AlertCircle, CheckCircle2, Loader2, RefreshCw, Server } from "lucide-react";
import { StatusPill } from "@/components/StatusPill";
import type { HealthResponse } from "@/lib/api/health";

export type BackendConnectionState =
  | { phase: "loading" }
  | {
      phase: "connected";
      health: HealthResponse;
      checkedAt: Date;
      baseUrl: string;
    }
  | {
      phase: "disconnected";
      message: string;
      checkedAt: Date;
      baseUrl: string | null;
      code?: string;
    }
  | { phase: "config_error"; message: string };

function formatCheckedAt(date: Date): string {
  return date.toLocaleString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function BackendStatusCard({
  state,
  onRetry,
  retrying = false,
}: {
  state: BackendConnectionState;
  onRetry: () => void;
  retrying?: boolean;
}) {
  const busy = state.phase === "loading" || retrying;

  return (
    <section className="card-soft p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-sky-100 text-sky-700">
            <Server className="h-5 w-5" />
          </span>
          <div>
            <h2 className="display text-lg font-bold text-text">Backend connection</h2>
            <p className="mt-0.5 text-xs text-text-soft">
              Live status from FastAPI <code className="font-mono">GET /health</code>
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onRetry}
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-2xl border border-line bg-white/80 px-3.5 py-2 text-sm font-bold text-text-muted shadow-sm transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RefreshCw className="h-4 w-4" />
          )}
          {busy ? "Checking…" : "Retry"}
        </button>
      </div>

      {state.phase === "loading" ? (
        <div className="flex items-center gap-3 rounded-2xl bg-slate-50/90 px-4 py-4 ring-1 ring-slate-100">
          <Loader2 className="h-5 w-5 animate-spin text-primary" />
          <div>
            <p className="text-sm font-bold text-text">Checking backend…</p>
            <p className="text-xs text-text-soft">Waiting for health response</p>
          </div>
        </div>
      ) : null}

      {state.phase === "connected" ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill tone="success">Connected</StatusPill>
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-700">
              <CheckCircle2 className="h-4 w-4" />
              {state.health.status}
            </span>
          </div>
          <dl className="grid gap-2 sm:grid-cols-2">
            <div className="rounded-2xl bg-slate-50/90 px-3.5 py-3 ring-1 ring-slate-100">
              <dt className="text-[11px] font-bold tracking-wide text-text-soft uppercase">
                Service
              </dt>
              <dd className="mt-1 text-sm font-bold text-text">{state.health.service}</dd>
            </div>
            <div className="rounded-2xl bg-slate-50/90 px-3.5 py-3 ring-1 ring-slate-100">
              <dt className="text-[11px] font-bold tracking-wide text-text-soft uppercase">
                Version
              </dt>
              <dd className="mt-1 text-sm font-bold text-text">{state.health.version}</dd>
            </div>
            <div className="rounded-2xl bg-slate-50/90 px-3.5 py-3 ring-1 ring-slate-100">
              <dt className="text-[11px] font-bold tracking-wide text-text-soft uppercase">
                Environment
              </dt>
              <dd className="mt-1 text-sm font-bold text-text">{state.health.env}</dd>
            </div>
            <div className="rounded-2xl bg-slate-50/90 px-3.5 py-3 ring-1 ring-slate-100">
              <dt className="text-[11px] font-bold tracking-wide text-text-soft uppercase">
                Last checked
              </dt>
              <dd className="mt-1 text-sm font-bold text-text">
                {formatCheckedAt(state.checkedAt)}
              </dd>
            </div>
          </dl>
          <p className="truncate font-mono text-[11px] text-text-soft" title={state.baseUrl}>
            {state.baseUrl}
          </p>
        </div>
      ) : null}

      {state.phase === "disconnected" ? (
        <div className="rounded-2xl border border-orange-100 bg-orange-50/70 px-4 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill tone="warn">Disconnected</StatusPill>
            {state.code ? (
              <span className="font-mono text-[11px] font-semibold text-orange-700">
                {state.code}
              </span>
            ) : null}
          </div>
          <div className="mt-3 flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-orange-600" />
            <div>
              <p className="text-sm font-bold text-text">{state.message}</p>
              <p className="mt-1 text-xs text-text-muted">
                Last attempt · {formatCheckedAt(state.checkedAt)}
                {state.baseUrl ? (
                  <>
                    {" · "}
                    <span className="font-mono">{state.baseUrl}</span>
                  </>
                ) : null}
              </p>
              <p className="mt-2 text-xs text-text-soft">
                Confirm the FastAPI server is running and{" "}
                <code className="font-mono">NEXT_PUBLIC_API_BASE_URL</code> is correct.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {state.phase === "config_error" ? (
        <div className="rounded-2xl border border-rose-100 bg-rose-50/70 px-4 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill tone="warn">Config error</StatusPill>
          </div>
          <div className="mt-3 flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <div>
              <p className="text-sm font-bold text-text">{state.message}</p>
              <p className="mt-2 text-xs text-text-soft">
                Copy <code className="font-mono">web/.env.local.example</code> to{" "}
                <code className="font-mono">web/.env.local</code>, set a valid URL, then
                restart <code className="font-mono">npm run dev</code>.
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
