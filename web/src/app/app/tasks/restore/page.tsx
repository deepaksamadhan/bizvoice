"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  bulkTasks,
  listTasks,
  restoreTask,
  type CrmTaskItem,
} from "@/lib/api/crm";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return "—";
  }
}

export default function RestoreTasksPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<CrmTaskItem[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState(90);

  const load = useCallback(async () => {
    try {
      const since = new Date();
      since.setDate(since.getDate() - days);
      const res = await listTasks({
        deleted_only: true,
        deleted_since: since.toISOString(),
        sort: "deleted",
        limit: 300,
      });
      setItems(res.items ?? []);
      setSelected(new Set());
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load deleted tasks"));
    }
  }, [days]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function restoreOne(id: string) {
    try {
      await restoreTask(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Restore failed"));
    }
  }

  async function restoreSelected() {
    if (!selected.size) return;
    try {
      await bulkTasks({
        task_ids: Array.from(selected),
        action: "restore",
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk restore failed"));
    }
  }

  return (
    <div className="space-y-4 pb-8">
      <Link
        href="/app/tasks"
        className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to tasks
      </Link>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <Panel className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="display text-[20px] font-medium tracking-tight text-text">
              Restore tasks
            </h1>
            <p className="mt-1 text-sm text-text-muted">
              Soft-deleted tasks from the last {days} days.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <Button
              disabled={!selected.size}
              onClick={() => void restoreSelected()}
            >
              Restore selected
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead>
              <tr className="text-text-muted">
                <th className="w-10 px-5 py-3">
                  <input
                    type="checkbox"
                    checked={
                      items.length > 0 && selected.size === items.length
                    }
                    onChange={() => {
                      if (selected.size === items.length) setSelected(new Set());
                      else setSelected(new Set(items.map((t) => t.id)));
                    }}
                    aria-label="Select all"
                  />
                </th>
                <th className="px-5 py-3 font-normal">Title</th>
                <th className="px-5 py-3 font-normal">Deleted at</th>
                <th className="px-5 py-3 font-normal">Assignee</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-5 py-10 text-center text-text-soft"
                  >
                    No deleted tasks in this range.
                  </td>
                </tr>
              ) : (
                items.map((t) => (
                  <tr key={t.id} className="border-t border-line">
                    <td className="px-5 py-3">
                      <input
                        type="checkbox"
                        checked={selected.has(t.id)}
                        onChange={() => {
                          setSelected((prev) => {
                            const next = new Set(prev);
                            if (next.has(t.id)) next.delete(t.id);
                            else next.add(t.id);
                            return next;
                          });
                        }}
                        aria-label={`Select ${t.title}`}
                      />
                    </td>
                    <td className="px-5 py-3 font-medium">{t.title}</td>
                    <td className="px-5 py-3 text-text-muted">
                      {formatWhen(t.soft_deleted_at)}
                    </td>
                    <td className="px-5 py-3 text-text-muted">
                      {t.assignee_name || "—"}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        variant="secondary"
                        className="h-8 text-xs"
                        onClick={() => void restoreOne(t.id)}
                      >
                        Restore
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
