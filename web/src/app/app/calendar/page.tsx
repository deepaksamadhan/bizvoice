"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createCalendarEvent,
  deleteCalendarEvent,
  listCalendarEvents,
  type CalendarEventItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function CalendarPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<CalendarEventItem[]>([]);
  const [title, setTitle] = useState("");
  const [startsAt, setStartsAt] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await listCalendarEvents();
      setItems(body.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load events"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onCreate() {
    if (!title.trim() || !startsAt) return;
    try {
      await createCalendarEvent({
        title: title.trim(),
        starts_at: new Date(startsAt).toISOString(),
        contact_phone: phone || undefined,
      });
      setTitle("");
      setStartsAt("");
      setPhone("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    }
  }

  return (
    <div>
      <PageHeader
        title="Calendar"
        description="Follow-ups and scheduled callbacks for the agent and team."
      />
      {error ? (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="card mb-6 grid gap-3 p-5 md:grid-cols-4">
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Event title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <input
          type="datetime-local"
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={startsAt}
          onChange={(e) => setStartsAt(e.target.value)}
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Contact phone"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
        />
        <button
          type="button"
          onClick={() => void onCreate()}
          className="rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white"
        >
          Add event
        </button>
      </div>

      <div className="card overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-bg-muted text-xs uppercase text-text-soft">
            <tr>
              <th className="px-4 py-3">Title</th>
              <th className="px-4 py-3">Starts</th>
              <th className="px-4 py-3">Phone</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {items.map((e) => (
              <tr key={e.id} className="border-b border-line last:border-0">
                <td className="px-4 py-3 font-medium">{e.title}</td>
                <td className="px-4 py-3 text-text-muted">
                  {e.starts_at ? new Date(e.starts_at).toLocaleString() : "—"}
                </td>
                <td className="px-4 py-3 text-text-muted">
                  {e.contact_phone || "—"}
                </td>
                <td className="px-4 py-3">
                  <StatusPill>{e.status}</StatusPill>
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    type="button"
                    className="text-xs font-semibold text-red-600"
                    onClick={() => void deleteCalendarEvent(e.id).then(load)}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
            {!items.length ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-text-soft">
                  No events scheduled.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
