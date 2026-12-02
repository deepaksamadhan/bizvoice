"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import {
  CreateTaskDrawer,
  EMPTY_TASK_DRAFT,
  taskToDraft,
  type TaskDraft,
} from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  TASK_BOARD_STATUSES,
  deleteTask,
  getContactTimeline,
  getTask,
  updateTask,
  type CrmTaskItem,
  type TimelineItem,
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

export default function TaskRecordPage() {
  const params = useParams<{ id: string }>();
  const taskId = params?.id;
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const [task, setTask] = useState<CrmTaskItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [draft, setDraft] = useState<TaskDraft>(EMPTY_TASK_DRAFT);
  const [busy, setBusy] = useState(false);
  const [activity, setActivity] = useState<TimelineItem[]>([]);
  const [activityContactId, setActivityContactId] = useState<string | null>(
    null,
  );

  const load = useCallback(async () => {
    if (!taskId) return;
    try {
      const row = await getTask(taskId);
      setTask(row);
      setDraft(taskToDraft(row));
      setError(null);

      const contactAssoc =
        (row.associations || []).find((a) => a.object_type === "contact") ||
        (row.contact_id
          ? {
              object_type: "contact" as const,
              object_id: row.contact_id,
              label: row.contact_name,
            }
          : null);
      if (contactAssoc?.object_id) {
        setActivityContactId(contactAssoc.object_id);
        try {
          const tl = await getContactTimeline(contactAssoc.object_id, {
            limit: 8,
          });
          setActivity(tl.items ?? []);
        } catch {
          setActivity([]);
        }
      } else {
        setActivityContactId(null);
        setActivity([]);
      }
    } catch (err) {
      setError(errMessage(err, "Task not found"));
      setTask(null);
      setActivity([]);
    }
  }, [taskId]);

  useEffect(() => {
    if (!ready || !tenantId || !taskId) return;
    void load();
  }, [ready, tenantId, taskId, load]);

  async function setStatus(status: string) {
    if (!task) return;
    setBusy(true);
    try {
      const updated = await updateTask(task.id, {
        status: status as CrmTaskItem["status"],
      });
      setTask(updated);
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete() {
    if (!task || !window.confirm("Delete this task?")) return;
    try {
      await deleteTask(task.id);
      router.push("/app/tasks");
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    }
  }

  if (!ready) {
    return <p className="p-6 text-sm text-text-muted">Loading…</p>;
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

      {!task ? (
        <Panel className="p-8 text-sm text-text-muted">
          {error || "Loading task…"}
        </Panel>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <div className="space-y-4">
            <Panel className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-wide text-text-soft">
                    Task
                  </p>
                  <h1 className="display mt-1 text-[24px] font-medium tracking-tight text-text">
                    {task.title}
                  </h1>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() =>
                      void setStatus(
                        task.status === "completed"
                          ? "not_started"
                          : "completed",
                      )
                    }
                  >
                    {task.status === "completed" ? "Reopen" : "Complete"}
                  </Button>
                  <Button variant="secondary" onClick={() => setEditOpen(true)}>
                    Edit
                  </Button>
                  <Button
                    variant="secondary"
                    className="text-alert"
                    onClick={() => void onDelete()}
                  >
                    Delete
                  </Button>
                </div>
              </div>

              <dl className="mt-6 grid gap-4 sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-text-soft">Stage</dt>
                  <dd className="mt-1">
                    <select
                      className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
                      value={
                        task.status === "open" ? "not_started" : task.status
                      }
                      onChange={(e) => void setStatus(e.target.value)}
                    >
                      {TASK_BOARD_STATUSES.map((col) => (
                        <option key={col.id} value={col.id}>
                          {col.label}
                        </option>
                      ))}
                    </select>
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-text-soft">Type</dt>
                  <dd className="mt-1 text-sm capitalize">{task.task_type}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-soft">Due</dt>
                  <dd className="mt-1 text-sm">{formatWhen(task.due_at)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-soft">Priority</dt>
                  <dd className="mt-1 text-sm capitalize">{task.priority}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-soft">Assignee</dt>
                  <dd className="mt-1 text-sm">{task.assignee_name || "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-text-soft">Queue</dt>
                  <dd className="mt-1 text-sm">{task.queue_name || "—"}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-xs text-text-soft">Notes</dt>
                  <dd className="mt-1 whitespace-pre-wrap text-sm text-text-muted">
                    {task.body || "—"}
                  </dd>
                </div>
              </dl>
            </Panel>

            <Panel className="p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-medium text-text">Activity</h2>
                {activityContactId ? (
                  <Link
                    href={`/app/contacts/${activityContactId}`}
                    className="text-xs text-info hover:underline"
                  >
                    View contact timeline
                  </Link>
                ) : null}
              </div>
              {!activityContactId ? (
                <p className="mt-3 text-sm text-text-soft">
                  Associate a contact to see recent timeline activity.
                </p>
              ) : activity.length === 0 ? (
                <p className="mt-3 text-sm text-text-soft">
                  No recent activity on the associated contact.
                </p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {activity.map((item) => (
                    <li
                      key={item.id}
                      className="rounded-[6px] border border-line px-3 py-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium capitalize text-text">
                          {item.category || item.activity_type || "Activity"}
                        </span>
                        <span className="text-[11px] text-text-soft">
                          {formatWhen(item.occurred_at)}
                        </span>
                      </div>
                      <p className="mt-1 text-sm text-text-muted">
                        {item.subject || item.body || "—"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>

          <Panel className="p-5">
            <h2 className="text-sm font-medium text-text">Associations</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {(task.associations || []).length === 0 ? (
                <li className="text-text-soft">No associations</li>
              ) : (
                (task.associations || []).map((a) => {
                  const href =
                    a.object_type === "contact"
                      ? `/app/contacts/${a.object_id}`
                      : a.object_type === "company"
                        ? `/app/companies/${a.object_id}`
                        : a.object_type === "deal"
                          ? `/app/deals/${a.object_id}`
                          : a.object_type === "lead"
                            ? `/app/leads/${a.object_id}`
                            : null;
                  return (
                    <li key={`${a.object_type}:${a.object_id}`}>
                      <span className="capitalize text-text-soft">
                        {a.object_type}
                      </span>
                      {": "}
                      {href ? (
                        <Link href={href} className="text-info hover:underline">
                          {a.label || a.object_id}
                        </Link>
                      ) : (
                        a.label || a.object_id
                      )}
                    </li>
                  );
                })
              )}
            </ul>
            <div className="mt-6 border-t border-line pt-4 text-xs text-text-soft">
              <p>Created {formatWhen(task.created_at)}</p>
              <p className="mt-1">Updated {formatWhen(task.updated_at)}</p>
              {task.completed_at ? (
                <p className="mt-1">Completed {formatWhen(task.completed_at)}</p>
              ) : null}
              {task.repeat_active ? (
                <p className="mt-1">
                  Repeats every {task.repeat_interval} {task.repeat_unit}
                </p>
              ) : null}
            </div>
          </Panel>
        </div>
      )}

      <CreateTaskDrawer
        open={editOpen}
        editing={task}
        draft={draft}
        onDraftChange={setDraft}
        tenantId={tenantId}
        onClose={() => setEditOpen(false)}
        onError={(msg) => setError(msg)}
        onSaved={() => {
          setEditOpen(false);
          void load();
        }}
      />
    </div>
  );
}
