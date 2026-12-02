"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getPlatformConversation,
  handoverPlatformConversation,
  listPlatformConversations,
  listPlatformMessages,
  patchPlatformConversation,
  replyPlatformConversation,
  type PlatformConversation,
  type PlatformMessage,
} from "@/lib/api/conversations";
import { listMembers, type MemberItem } from "@/lib/api/rbac";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function label(c: PlatformConversation): string {
  return c.subject || c.channel || c.id.slice(0, 8);
}

export default function InboxPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<PlatformConversation[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<PlatformConversation | null>(null);
  const [messages, setMessages] = useState<PlatformMessage[]>([]);
  const [channel, setChannel] = useState("");
  const [status, setStatus] = useState("open");
  const [draft, setDraft] = useState("");
  const [handoverNote, setHandoverNote] = useState("");
  const [handoverAssignee, setHandoverAssignee] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const body = await listPlatformConversations({
        channel: channel || undefined,
        status: status || undefined,
      });
      const list = body.items ?? [];
      setItems(list);
      setSelectedId((prev) => {
        if (prev && list.some((c) => c.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load inbox"));
    } finally {
      setLoading(false);
    }
  }, [channel, status]);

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
      setError(errMessage(err, "Failed to load thread"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadList();
    void listMembers(tenantId)
      .then((body) => setMembers(body.items ?? []))
      .catch(() => setMembers([]));
  }, [ready, tenantId, loadList]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadDetail(selectedId);
  }, [ready, tenantId, selectedId, loadDetail]);

  useEffect(() => {
    if (!ready || !tenantId || !selectedId) return;
    const t = window.setInterval(() => {
      void loadDetail(selectedId);
      void loadList();
    }, 8000);
    return () => window.clearInterval(t);
  }, [ready, tenantId, selectedId, loadDetail, loadList]);

  async function onToggleStatus() {
    if (!detail) return;
    setBusy(true);
    setNotice(null);
    try {
      const next = detail.status === "open" ? "closed" : "open";
      const updated = await patchPlatformConversation(detail.id, {
        status: next,
      });
      setDetail(updated);
      await loadList();
      setNotice(`Marked ${next}`);
    } catch (err) {
      setError(errMessage(err, "Status update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAssign(userId: string) {
    if (!detail) return;
    setBusy(true);
    try {
      const updated = await patchPlatformConversation(
        detail.id,
        userId
          ? { assigned_user_id: userId }
          : { clear_assigned_user_id: true, assigned_user_id: null },
      );
      setDetail(updated);
      await loadList();
    } catch (err) {
      setError(errMessage(err, "Assign failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onReply(e: FormEvent) {
    e.preventDefault();
    if (!detail || !draft.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      await replyPlatformConversation(detail.id, draft.trim());
      setDraft("");
      await loadDetail(detail.id);
      await loadList();
      setNotice("Reply sent");
    } catch (err) {
      setError(errMessage(err, "Reply failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onHandover() {
    if (!detail) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await handoverPlatformConversation(detail.id, {
        assigned_user_id: handoverAssignee || null,
        subject: detail.subject,
        note: handoverNote.trim() || null,
        priority: "normal",
      });
      setHandoverNote("");
      setDetail(result.conversation);
      await loadDetail(detail.id);
      await loadList();
      setNotice(
        `Handed over → ticket #${result.ticket.number}`,
      );
    } catch (err) {
      setError(errMessage(err, "Handover failed"));
    } finally {
      setBusy(false);
    }
  }

  const canReply =
    detail?.channel === "whatsapp" || detail?.channel === "website";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inbox"
        description="Unified operator inbox with assign, reply, and support handover (M11/M13)."
      />

      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <select
          className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
          value={channel}
          onChange={(e) => setChannel(e.target.value)}
        >
          <option value="">All channels</option>
          <option value="whatsapp">WhatsApp</option>
          <option value="website">Website</option>
          <option value="voice">Voice</option>
        </select>
        <select
          className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Any status</option>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
        </select>
        <StatusPill tone={loading ? "info" : "success"}>
          {loading ? "Loading" : `${items.length} threads`}
        </StatusPill>
      </div>

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <section className="rounded-3xl border border-black/5 bg-white/80 p-3 shadow-sm">
          {items.length === 0 && !loading ? (
            <p className="p-3 text-sm text-text-muted">
              No platform conversations. Channel traffic dual-writes here.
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
                        <span className="truncate text-sm font-bold text-text">
                          {label(c)}
                        </span>
                        <StatusPill tone="muted">{c.channel}</StatusPill>
                      </div>
                      <div className="mt-0.5 text-[11px] text-text-muted">
                        {c.status}
                        {c.last_activity_at
                          ? ` · ${new Date(c.last_activity_at).toLocaleString()}`
                          : ""}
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
                <h2 className="text-base font-bold text-text">{label(detail)}</h2>
                <StatusPill tone="muted">{detail.channel}</StatusPill>
                <StatusPill
                  tone={detail.status === "open" ? "success" : "warn"}
                >
                  {detail.status}
                </StatusPill>
                {detail.contact_id ? (
                  <Link
                    href={`/app/contacts/${detail.contact_id}`}
                    className="text-xs font-bold text-sky-700 hover:underline"
                  >
                    Contact
                  </Link>
                ) : null}
                {detail.support_ticket_id ? (
                  <Link
                    href={`/app/tickets/${detail.support_ticket_id}`}
                    className="text-xs font-bold text-sky-700 hover:underline"
                  >
                    Ticket
                  </Link>
                ) : null}
                {detail.channel === "voice" ? (
                  <Link
                    href="/app/voice"
                    className="text-xs font-bold text-sky-700 hover:underline"
                  >
                    Open Calls
                  </Link>
                ) : null}
              </div>

              <div className="mb-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onToggleStatus()}
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold disabled:opacity-50"
                >
                  Mark {detail.status === "open" ? "closed" : "open"}
                </button>
                <select
                  className="h-9 rounded-xl border border-line bg-white px-3 text-xs"
                  value={detail.assigned_user_id || ""}
                  disabled={busy}
                  onChange={(e) => void onAssign(e.target.value)}
                >
                  <option value="">Unassigned</option>
                  {members.map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {m.email} ({m.membership_role})
                    </option>
                  ))}
                </select>
              </div>

              <div className="mb-4 rounded-2xl border border-dashed border-line p-3">
                <div className="mb-2 text-[11px] font-bold uppercase tracking-wide text-text-soft">
                  Hand over to support
                </div>
                <div className="flex flex-wrap gap-2">
                  <select
                    className="h-9 rounded-xl border border-line bg-white px-3 text-xs"
                    value={handoverAssignee}
                    disabled={busy}
                    onChange={(e) => setHandoverAssignee(e.target.value)}
                  >
                    <option value="">Keep current / unassigned</option>
                    {members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.email}
                      </option>
                    ))}
                  </select>
                  <input
                    className="h-9 min-w-[180px] flex-1 rounded-xl border border-line px-3 text-xs"
                    placeholder="Handover note (optional)"
                    value={handoverNote}
                    onChange={(e) => setHandoverNote(e.target.value)}
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onHandover()}
                    className="rounded-full bg-primary px-3 py-1.5 text-xs font-normal text-white disabled:opacity-50"
                  >
                    Create ticket
                  </button>
                </div>
              </div>

              <div className="mb-4 max-h-[420px] space-y-2 overflow-y-auto">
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
                        <div className="mb-1 flex justify-between text-[10px] font-bold uppercase tracking-wide text-text-soft">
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

              {canReply ? (
                <form onSubmit={onReply} className="flex flex-wrap gap-2">
                  <input
                    className="h-10 min-w-[220px] flex-1 rounded-xl border border-line px-3 text-sm"
                    placeholder={
                      detail.channel === "website"
                        ? "Reply to website visitor…"
                        : "Reply on WhatsApp…"
                    }
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                  />
                  <button
                    type="submit"
                    disabled={busy || !draft.trim()}
                    className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
                  >
                    Send
                  </button>
                </form>
              ) : (
                <p className="text-xs text-text-muted">
                  Voice threads are read-only here. Use Calls for voice ops; channel
                  admin remains under WhatsApp.
                </p>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
