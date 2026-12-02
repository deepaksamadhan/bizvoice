"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { listMembers, type MemberItem } from "@/lib/api/rbac";
import {
  addSupportTicketNote,
  getSupportTicket,
  listSupportTicketEvents,
  updateSupportTicket,
  type SupportTicket,
  type SupportTicketEvent,
} from "@/lib/api/support";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function TicketDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const { ready, tenantId } = useAuth();
  const [ticket, setTicket] = useState<SupportTicket | null>(null);
  const [events, setEvents] = useState<SupportTicketEvent[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [t, ev] = await Promise.all([
        getSupportTicket(id),
        listSupportTicketEvents(id),
      ]);
      setTicket(t);
      setEvents(ev.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load ticket"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId || !id) return;
    void load();
    void listMembers(tenantId)
      .then((body) => setMembers(body.items ?? []))
      .catch(() => setMembers([]));
  }, [ready, tenantId, id, load]);

  async function onStatus(status: string) {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await updateSupportTicket(id, { status });
      setTicket(updated);
      await load();
    } catch (err) {
      setError(errMessage(err, "Status update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAssign(userId: string) {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await updateSupportTicket(
        id,
        userId
          ? { assigned_user_id: userId }
          : { clear_assigned_user_id: true, assigned_user_id: null },
      );
      setTicket(updated);
      await load();
    } catch (err) {
      setError(errMessage(err, "Assign failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAddNote() {
    if (!id || !note.trim()) return;
    setBusy(true);
    try {
      await addSupportTicketNote(id, note.trim());
      setNote("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not add note"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={ticket ? `#${ticket.number} · ${ticket.subject}` : "Ticket"}
        description="Support ticket detail, assignment, and internal notes."
      />
      <Link
        href="/app/tickets"
        className="text-xs font-bold text-sky-700 hover:underline"
      >
        ← All tickets
      </Link>

      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      {!ticket ? (
        <p className="text-sm text-text-muted">Loading…</p>
      ) : (
        <>
          <section className="card space-y-4 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill
                tone={
                  ticket.status === "open"
                    ? "success"
                    : ticket.status === "pending"
                      ? "warn"
                      : "muted"
                }
              >
                {ticket.status}
              </StatusPill>
              <StatusPill tone="muted">{ticket.priority}</StatusPill>
              {ticket.source_channel ? (
                <StatusPill tone="info">{ticket.source_channel}</StatusPill>
              ) : null}
            </div>
            {ticket.description ? (
              <p className="text-sm text-text-muted whitespace-pre-wrap">
                {ticket.description}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <select
                className="h-9 rounded-xl border border-line bg-white px-3 text-xs"
                value={ticket.status}
                disabled={busy}
                onChange={(e) => void onStatus(e.target.value)}
              >
                <option value="open">Open</option>
                <option value="pending">Pending</option>
                <option value="resolved">Resolved</option>
                <option value="closed">Closed</option>
              </select>
              <select
                className="h-9 rounded-xl border border-line bg-white px-3 text-xs"
                value={ticket.assigned_user_id || ""}
                disabled={busy}
                onChange={(e) => void onAssign(e.target.value)}
              >
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.email}
                  </option>
                ))}
              </select>
              {ticket.conversation_id ? (
                <Link
                  href="/app/inbox"
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold text-sky-700"
                >
                  Open inbox
                </Link>
              ) : null}
              {ticket.contact_id ? (
                <Link
                  href={`/app/contacts/${ticket.contact_id}`}
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold text-sky-700"
                >
                  Contact
                </Link>
              ) : null}
            </div>
          </section>

          <section className="card space-y-3 p-5">
            <h2 className="text-sm font-bold text-text">Internal note</h2>
            <div className="flex flex-wrap gap-2">
              <input
                className="h-10 min-w-[220px] flex-1 rounded-xl border border-line px-3 text-sm"
                placeholder="Add an internal note…"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <button
                type="button"
                disabled={busy || !note.trim()}
                onClick={() => void onAddNote()}
                className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
              >
                Add note
              </button>
            </div>
          </section>

          <section className="card p-5">
            <h2 className="mb-3 text-sm font-bold text-text">Events</h2>
            {events.length === 0 ? (
              <p className="text-sm text-text-muted">No events.</p>
            ) : (
              <ul className="space-y-2">
                {events.map((e) => (
                  <li
                    key={e.id}
                    className="rounded-2xl bg-slate-50 px-3 py-2 text-sm"
                  >
                    <div className="flex justify-between gap-2 text-[10px] font-bold uppercase tracking-wide text-text-soft">
                      <span>{e.event_type}</span>
                      <span>
                        {e.created_at
                          ? new Date(e.created_at).toLocaleString()
                          : ""}
                      </span>
                    </div>
                    {e.body ? (
                      <div className="mt-1 whitespace-pre-wrap text-text">
                        {e.body}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
