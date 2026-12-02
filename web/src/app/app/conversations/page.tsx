"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getPlatformConversation,
  listPlatformConversations,
  listPlatformMessages,
  type PlatformConversation,
  type PlatformMessage,
} from "@/lib/api/conversations";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function ConversationsPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<PlatformConversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<PlatformConversation | null>(null);
  const [messages, setMessages] = useState<PlatformMessage[]>([]);
  const [channel, setChannel] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const body = await listPlatformConversations({
        channel: channel || undefined,
      });
      const list = body.items ?? [];
      setItems(list);
      setSelectedId((prev) => {
        if (prev && list.some((c) => c.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load conversations"));
    } finally {
      setLoading(false);
    }
  }, [channel]);

  const loadDetail = useCallback(async (id: string | null) => {
    if (!id) {
      setDetail(null);
      setMessages([]);
      return;
    }
    try {
      const [conv, msgs] = await Promise.all([
        getPlatformConversation(id),
        listPlatformMessages(id),
      ]);
      setDetail(conv);
      setMessages(msgs.items ?? []);
    } catch (err) {
      setDetail(null);
      setMessages([]);
      setError(errMessage(err, "Failed to load conversation"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadDetail(selectedId);
  }, [ready, tenantId, selectedId, loadDetail]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Conversations"
        description="Read-only platform store (M4). Operators should use Inbox for assign/reply."
      />

      {error ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <select
          className="h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
          value={channel}
          onChange={(e) => setChannel(e.target.value)}
        >
          <option value="">All channels</option>
          <option value="whatsapp">WhatsApp</option>
          <option value="website">Website</option>
          <option value="voice">Voice</option>
        </select>
        <StatusPill tone={loading ? "info" : "success"}>
          {loading ? "Loading" : `${items.length} conversations`}
        </StatusPill>
      </div>

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <section className="rounded-3xl border border-black/5 bg-white/80 p-4 shadow-sm">
          {items.length === 0 && !loading ? (
            <p className="text-sm text-text-muted">
              No platform conversations yet. Channel traffic dual-writes here.
            </p>
          ) : (
            <ul className="space-y-1">
              {items.map((c) => {
                const active = c.id === selectedId;
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(c.id)}
                      className={`w-full rounded-2xl px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-sky-50 ring-1 ring-sky-200"
                          : "hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold text-text">
                          {c.subject || c.channel}
                        </span>
                        <StatusPill tone="muted">{c.channel}</StatusPill>
                      </div>
                      <div className="mt-0.5 text-[11px] text-text-muted">
                        {c.last_activity_at
                          ? new Date(c.last_activity_at).toLocaleString()
                          : c.created_at
                            ? new Date(c.created_at).toLocaleString()
                            : "—"}{" "}
                        · {c.status}
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          {!detail ? (
            <p className="text-sm text-text-muted">Select a conversation.</p>
          ) : (
            <>
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-text">
                  {detail.subject || detail.id.slice(0, 8)}
                </h2>
                <StatusPill tone="muted">{detail.channel}</StatusPill>
                <StatusPill tone="success">{detail.status}</StatusPill>
              </div>
              {(detail.participants?.length ?? 0) > 0 ? (
                <p className="mb-3 text-xs text-text-muted">
                  Participants:{" "}
                  {detail.participants!
                    .map((p) => p.display_name || p.external_id || p.role)
                    .join(", ")}
                </p>
              ) : null}
              <div className="max-h-[560px] space-y-2 overflow-y-auto">
                {messages.length === 0 ? (
                  <p className="text-sm text-text-muted">No messages.</p>
                ) : (
                  messages.map((m) => {
                    const inbound = m.direction === "inbound";
                    return (
                      <div
                        key={m.id}
                        className={`rounded-2xl px-3 py-2 text-sm ${
                          inbound
                            ? "bg-slate-100 text-text"
                            : "bg-sky-50 text-sky-950"
                        }`}
                      >
                        <div className="mb-1 flex items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-wide text-text-soft">
                          <span>
                            {m.direction} · {m.sender_role}
                          </span>
                          <span>
                            {m.created_at
                              ? new Date(m.created_at).toLocaleString()
                              : ""}
                          </span>
                        </div>
                        <div className="whitespace-pre-wrap">
                          {m.body || `(${m.content_type})`}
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
    </div>
  );
}
