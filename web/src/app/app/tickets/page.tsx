"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { listMembers, type MemberItem } from "@/lib/api/rbac";
import {
  createSupportTicket,
  listSupportTickets,
  type SupportTicket,
} from "@/lib/api/support";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function TicketsPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<SupportTicket[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [status, setStatus] = useState("open");
  const [subject, setSubject] = useState("");
  const [priority, setPriority] = useState("normal");
  const [assignee, setAssignee] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const body = await listSupportTickets({
        status: status || undefined,
      });
      setItems(body.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load tickets"));
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
    void listMembers(tenantId)
      .then((body) => setMembers(body.items ?? []))
      .catch(() => setMembers([]));
  }, [ready, tenantId, load]);

  async function onCreate() {
    if (!subject.trim()) return;
    setBusy(true);
    try {
      await createSupportTicket({
        subject: subject.trim(),
        priority,
        assigned_user_id: assignee || null,
      });
      setSubject("");
      setAssignee("");
      setPriority("normal");
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tickets"
        description="Support tickets and conversation handovers (M13)."
      />
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="card grid gap-3 p-5 md:grid-cols-5">
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm md:col-span-2"
          placeholder="Ticket subject"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
        />
        <select
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={priority}
          onChange={(e) => setPriority(e.target.value)}
        >
          <option value="low">Low</option>
          <option value="normal">Normal</option>
          <option value="high">High</option>
        </select>
        <select
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={assignee}
          onChange={(e) => setAssignee(e.target.value)}
        >
          <option value="">Unassigned</option>
          {members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.email}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={busy || !subject.trim()}
          onClick={() => void onCreate()}
          className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
        >
          Create ticket
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <select
          className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Any status</option>
          <option value="open">Open</option>
          <option value="pending">Pending</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
        <StatusPill tone={loading ? "info" : "success"}>
          {loading ? "Loading" : `${items.length} tickets`}
        </StatusPill>
      </div>

      <section className="overflow-hidden rounded-3xl border border-black/5 bg-white/80 shadow-sm">
        {items.length === 0 && !loading ? (
          <p className="p-5 text-sm text-text-muted">
            No tickets yet. Create one here or hand over from Inbox.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((t) => (
              <li key={t.id}>
                <Link
                  href={`/app/tickets/${t.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50"
                >
                  <div>
                    <div className="text-sm font-bold text-text">
                      #{t.number} · {t.subject}
                    </div>
                    <div className="mt-0.5 text-[11px] text-text-muted">
                      {t.source_channel || "manual"}
                      {t.updated_at
                        ? ` · ${new Date(t.updated_at).toLocaleString()}`
                        : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusPill tone="muted">{t.priority}</StatusPill>
                    <StatusPill
                      tone={
                        t.status === "open"
                          ? "success"
                          : t.status === "pending"
                            ? "warn"
                            : "muted"
                      }
                    >
                      {t.status}
                    </StatusPill>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
