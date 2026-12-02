"use client";

import { useCallback, useEffect, useState } from "react";
import { PhoneIncoming, PhoneOutgoing } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getCall,
  listCalls,
  type VoiceCallItem,
  type VoiceTranscriptLine,
} from "@/lib/api/voice";
import { hangupCall, placeOutboundCall, transferCall } from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

const LIVE_STATUSES = new Set(["active", "ringing", "queued"]);

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function formatDuration(sec: number | null): string {
  if (sec == null) return "—";
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function formatTime(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function statusTone(status: string) {
  const s = status.toLowerCase();
  if (s === "completed" || s === "active") return "success" as const;
  if (s === "failed" || s === "missed") return "warn" as const;
  return "muted" as const;
}

function formatMoney(amount: number | null | undefined, currency = "USD"): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 4,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(4)}`;
  }
}

function formatCallCostShort(cost: VoiceCallItem["cost"]): string | null {
  if (!cost?.available) return null;
  const total = cost.total;
  if (total?.amount != null && total.currency && total.currency !== "MIXED") {
    return formatMoney(total.amount, total.currency);
  }
  const parts = Object.entries(total?.by_currency ?? {});
  if (!parts.length) return null;
  return parts.map(([cur, amt]) => formatMoney(amt, cur)).join(" + ");
}

function aiCostLabel(provider?: string | null): string {
  const p = (provider || "").toLowerCase();
  if (p.includes("sarvam")) return "Sarvam";
  if (p.includes("deepseek")) return "Sarvam";
  if (p.includes("voxtral") || p.includes("mistral")) return "Sarvam";
  if (p === "openai" || p.startsWith("openai")) return "OpenAI";
  return provider ? provider : "AI";
}

export default function VoicePage() {
  const { ready, tenantId, tenants } = useAuth();
  const tenantLabel =
    tenants.find((t) => t.id === tenantId)?.name ?? tenantId ?? "—";

  const [calls, setCalls] = useState<VoiceCallItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<VoiceCallItem | null>(null);
  const [messages, setMessages] = useState<VoiceTranscriptLine[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dialTo, setDialTo] = useState("");
  const [dialBusy, setDialBusy] = useState(false);

  const load = useCallback(async (opts?: { silent?: boolean }) => {
    const silent = Boolean(opts?.silent);
    if (!silent) setLoading(true);
    if (!silent) setError(null);
    try {
      const body = await listCalls();
      const items = body.items ?? [];
      setCalls(items);
      setSelectedId((prev) => {
        if (prev && items.some((c) => c.id === prev)) return prev;
        return items[0]?.id ?? null;
      });
    } catch (err) {
      if (!silent) {
        setCalls([]);
        setError(errMessage(err, "Failed to load calls"));
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  // Poll while any call is live so Hang up / Transfer stay accurate.
  // Silent: do not swap the page to "Loading…" (that was the flicker).
  const hasLive = calls.some((c) => LIVE_STATUSES.has(c.status));
  useEffect(() => {
    if (!ready || !tenantId || !hasLive) return;
    const id = window.setInterval(() => {
      void load({ silent: true });
    }, 3000);
    return () => window.clearInterval(id);
  }, [ready, tenantId, hasLive, load]);

  // Load transcript/detail only when selection changes — not on every list poll.
  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setMessages([]);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const body = await getCall(selectedId);
        if (cancelled) return;
        setDetail(body.call);
        setMessages(body.messages ?? []);
      } catch (err) {
        if (!cancelled) {
          setDetail(null);
          setMessages([]);
          setError(errMessage(err, "Failed to load call detail"));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // Keep selected row status in sync from the list poll without a second GET.
  useEffect(() => {
    if (!selectedId) return;
    const row = calls.find((c) => c.id === selectedId);
    if (!row) return;
    setDetail((prev) => (prev && prev.id === row.id ? { ...prev, ...row } : prev));
  }, [calls, selectedId]);

  // While the selected call is live, refresh transcript periodically.
  const detailLive = detail ? LIVE_STATUSES.has(detail.status) : false;
  useEffect(() => {
    if (!selectedId || !detailLive) return;
    const id = window.setInterval(() => {
      void (async () => {
        try {
          const body = await getCall(selectedId);
          setDetail(body.call);
          setMessages(body.messages ?? []);
        } catch {
          /* keep last good transcript during transient poll errors */
        }
      })();
    }, 3000);
    return () => window.clearInterval(id);
  }, [selectedId, detailLive]);

  const completed = calls.filter((c) => c.status === "completed").length;

  async function onDial() {
    if (!dialTo.trim()) return;
    setDialBusy(true);
    setError(null);
    try {
      await placeOutboundCall({ to: dialTo.trim(), purpose: "console_dial" });
      setDialTo("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Outbound dial failed"));
    } finally {
      setDialBusy(false);
    }
  }

  async function onTransfer() {
    if (!selectedId) return;
    setDialBusy(true);
    setError(null);
    try {
      await transferCall(selectedId, { reason: "console transfer" });
      await load();
    } catch (err) {
      setError(errMessage(err, "Transfer failed"));
    } finally {
      setDialBusy(false);
    }
  }

  async function onHangup() {
    if (!selectedId) return;
    setDialBusy(true);
    setError(null);
    try {
      await hangupCall(selectedId);
      await load();
    } catch (err) {
      setError(errMessage(err, "Hangup failed"));
    } finally {
      setDialBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Calls"
        description={`Live call log for ${tenantLabel}. Inbound is answered by the AI (no pick-up button). Hang up / Transfer appear while a call is active. Keep OpenAI webhook pointed at your current ngrok URL.`}
        actions={
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading || !tenantId}
            className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold disabled:opacity-60"
          >
            Refresh
          </button>
        }
      />

      <div className="card mb-4 flex flex-wrap items-end gap-3 p-4">
        <label className="min-w-[220px] flex-1 space-y-1 text-sm">
          <span className="font-medium text-text-muted">Outbound dial</span>
          <input
            className="w-full rounded-xl border border-line px-3 py-2"
            placeholder="+91…"
            value={dialTo}
            onChange={(e) => setDialTo(e.target.value)}
          />
        </label>
        <button
          type="button"
          disabled={dialBusy || !dialTo.trim()}
          onClick={() => void onDial()}
          className="rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
        >
          Place call
        </button>
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-text-soft">
            Total
          </div>
          <div className="mt-1 text-2xl font-bold">{calls.length}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-text-soft">
            Completed
          </div>
          <div className="mt-1 text-2xl font-bold">{completed}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-text-soft">
            Avg duration
          </div>
          <div className="mt-1 text-2xl font-bold">
            {formatDuration(
              calls.length
                ? Math.round(
                    calls.reduce((a, c) => a + (c.duration_sec || 0), 0) / calls.length,
                  )
                : null,
            )}
          </div>
        </div>
      </div>

      {error ? (
        <p className="mb-4 rounded-2xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {error}
        </p>
      ) : null}

      {!ready || loading ? (
        <p className="text-sm text-text-muted">Loading calls…</p>
      ) : (
        <div className="grid min-h-[480px] gap-4 lg:grid-cols-[360px_minmax(0,1fr)]">
          <aside className="card max-h-[70vh] overflow-y-auto">
            {calls.length === 0 ? (
              <p className="p-6 text-sm text-text-muted">
                No calls yet. Place a call to your Vobiz DID routed to OpenAI Realtime;
                accepted sessions are logged here.
              </p>
            ) : (
              <ul>
                {calls.map((c) => {
                  const active = c.id === selectedId;
                  const Icon =
                    c.direction === "outbound" ? PhoneOutgoing : PhoneIncoming;
                  return (
                    <li key={c.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedId(c.id)}
                        className={`flex w-full items-start gap-3 border-b border-line px-4 py-3 text-left ${
                          active ? "bg-sky-50" : "hover:bg-bg-muted/50"
                        }`}
                      >
                        <Icon className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-bold">
                            {c.from_e164 || c.to_e164 || "Unknown"}
                          </span>
                          <span className="mt-0.5 block text-[11px] text-text-soft">
                            {formatTime(c.started_at)} · {formatDuration(c.duration_sec)}
                            {formatCallCostShort(c.cost)
                              ? ` · ${formatCallCostShort(c.cost)}`
                              : ""}
                          </span>
                        </span>
                        <StatusPill tone={statusTone(c.status)}>{c.status}</StatusPill>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </aside>

          <section className="card flex max-h-[70vh] flex-col overflow-hidden">
            {!detail ? (
              <div className="flex flex-1 items-center justify-center p-8 text-sm text-text-muted">
                Select a call
              </div>
            ) : (
              <>
                <div className="border-b border-line px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold">
                        {detail.from_e164 || "Unknown caller"} →{" "}
                        {detail.to_e164 || "DID"}
                      </div>
                      <div className="font-mono text-[11px] text-text-muted">
                        {detail.provider_call_id}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {detailLive ? (
                        <>
                          <button
                            type="button"
                            disabled={dialBusy}
                            onClick={() => void onTransfer()}
                            className="rounded-xl border border-line px-3 py-1.5 text-xs font-semibold"
                          >
                            Transfer
                          </button>
                          <button
                            type="button"
                            disabled={dialBusy}
                            onClick={() => void onHangup()}
                            className="rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                          >
                            Hang up
                          </button>
                        </>
                      ) : null}
                      <StatusPill tone={statusTone(detail.status)}>
                        {detail.status}
                      </StatusPill>
                    </div>
                  </div>
                </div>
                <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4">
                  {detail.cost?.available ? (
                    <div className="rounded-2xl border border-line bg-bg-muted/60 p-3 text-sm">
                      <div className="text-xs font-semibold uppercase tracking-wide text-text-soft">
                        Call cost
                      </div>
                      <div className="mt-2 grid gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
                        <div>
                          <div className="text-[11px] text-text-soft">
                            {aiCostLabel(detail.cost.openai?.provider)}
                          </div>
                          <div className="font-semibold">
                            {detail.cost.openai?.amount != null
                              ? `${formatMoney(
                                  detail.cost.openai.amount,
                                  detail.cost.openai.currency || "USD",
                                )}${detail.cost.openai.estimated ? " est." : ""}`
                              : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[11px] text-text-soft">Vobiz</div>
                          <div className="font-semibold">
                            {detail.cost.vobiz?.amount != null
                              ? `${formatMoney(
                                  detail.cost.vobiz.amount,
                                  detail.cost.vobiz.currency || "USD",
                                )}${detail.cost.vobiz.estimated ? " est." : ""}`
                              : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[11px] text-text-soft">
                            Economy quote
                          </div>
                          <div className="font-semibold">
                            {detail.cost.economy_quote?.amount != null
                              ? `${formatMoney(
                                  detail.cost.economy_quote.amount,
                                  detail.cost.economy_quote.currency || "INR",
                                )}${detail.cost.economy_quote.estimated ? " est." : ""}`
                              : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[11px] text-text-soft">Total</div>
                          <div className="font-semibold">
                            {formatCallCostShort(detail.cost) ?? "—"}
                          </div>
                        </div>
                      </div>
                      {detail.cost.openai?.note ? (
                        <p className="mt-2 text-[11px] text-text-soft">
                          {detail.cost.openai.note}
                        </p>
                      ) : null}
                      {detail.cost.vobiz?.note ? (
                        <p className="mt-1 text-[11px] text-text-soft">
                          {detail.cost.vobiz.note}
                        </p>
                      ) : null}
                      {detail.cost.economy_quote?.note ? (
                        <p className="mt-1 text-[11px] text-text-soft">
                          {detail.cost.economy_quote.note}
                        </p>
                      ) : null}
                    </div>
                  ) : null}
                  {messages.length === 0 ? (
                    <p className="text-sm text-text-muted">No transcript lines yet.</p>
                  ) : (
                    messages.map((m) => {
                      const assistant = m.role === "assistant";
                      return (
                        <div
                          key={m.id}
                          className={`flex ${assistant ? "justify-end" : "justify-start"}`}
                        >
                          <div
                            className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm ${
                              assistant
                                ? "bg-primary text-white"
                                : "border border-line bg-bg-muted text-text"
                            }`}
                          >
                            <p className="whitespace-pre-wrap break-words">{m.text}</p>
                            <div
                              className={`mt-1 text-[10px] ${
                                assistant ? "text-white/80" : "text-text-soft"
                              }`}
                            >
                              {m.role} · {formatTime(m.created_at)}
                            </div>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
