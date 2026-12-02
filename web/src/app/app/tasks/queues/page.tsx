"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Pencil, Plus, Trash2 } from "lucide-react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  createTaskQueue,
  deleteTaskQueue,
  listTaskQueues,
  listTenantMembers,
  updateTaskQueue,
  type TaskQueueItem,
  type TenantMember,
} from "@/lib/api/crm";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const PAGE_SIZE = 25;

export default function TaskQueuesPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<TaskQueueItem[]>([]);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [q, setQ] = useState("");
  const [qDebounced, setQDebounced] = useState("");
  const [createdBy, setCreatedBy] = useState("all");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [accessType, setAccessType] = useState<"private" | "shared">("private");
  const [createMembers, setCreateMembers] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<TaskQueueItem | null>(null);
  const [editName, setEditName] = useState("");
  const [editAccess, setEditAccess] = useState<"private" | "shared">("private");
  const [editMembers, setEditMembers] = useState<string[]>([]);
  const [editBusy, setEditBusy] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => setQDebounced(q), 250);
    return () => window.clearTimeout(t);
  }, [q]);

  const load = useCallback(async () => {
    try {
      const [queues, mem] = await Promise.all([
        listTaskQueues({
          q: qDebounced.trim() || undefined,
          created_by_user_id: createdBy !== "all" ? createdBy : undefined,
          limit: PAGE_SIZE,
          offset,
        }),
        tenantId
          ? listTenantMembers(tenantId)
          : Promise.resolve({ items: [] as TenantMember[] }),
      ]);
      setItems(queues.items ?? []);
      setMembers(mem.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load queues"));
    }
  }, [qDebounced, createdBy, offset, tenantId]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onCreate() {
    if (!name.trim()) {
      setError("Queue name is required");
      return;
    }
    setBusy(true);
    try {
      await createTaskQueue({
        name: name.trim(),
        access_type: accessType,
        member_user_ids:
          accessType === "shared" ? createMembers : undefined,
      });
      setName("");
      setCreateMembers([]);
      setOffset(0);
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  function openEdit(row: TaskQueueItem) {
    setEditing(row);
    setEditName(row.name);
    setEditAccess(row.access_type);
    setEditMembers(row.member_user_ids || []);
  }

  async function onSaveEdit() {
    if (!editing || !editName.trim()) return;
    setEditBusy(true);
    try {
      await updateTaskQueue(editing.id, {
        name: editName.trim(),
        access_type: editAccess,
        member_user_ids: editAccess === "shared" ? editMembers : [],
      });
      setEditing(null);
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setEditBusy(false);
    }
  }

  async function onDelete(id: string) {
    if (!window.confirm("Delete this queue?")) return;
    try {
      await deleteTaskQueue(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    }
  }

  function toggleMember(
    list: string[],
    setList: (v: string[]) => void,
    userId: string,
  ) {
    setList(
      list.includes(userId)
        ? list.filter((id) => id !== userId)
        : [...list, userId],
    );
  }

  const memberLabel = (userId: string) => {
    const m = members.find((x) => x.user_id === userId);
    return m?.full_name || m?.email || userId.slice(0, 8);
  };

  return (
    <div className="space-y-4 pb-8">
      <div className="flex items-center gap-3">
        <Link
          href="/app/tasks"
          className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
        >
          <ArrowLeft className="h-4 w-4" />
          Back
        </Link>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <Panel className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-start sm:justify-between">
          <h1 className="display text-[20px] font-medium tracking-tight text-text">
            Task queues
          </h1>
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-end gap-2">
              <input
                className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
                placeholder="New queue name"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <select
                className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
                value={accessType}
                onChange={(e) =>
                  setAccessType(e.target.value as "private" | "shared")
                }
              >
                <option value="private">Private</option>
                <option value="shared">Shared</option>
              </select>
              <Button disabled={busy} onClick={() => void onCreate()}>
                <Plus className="h-4 w-4" />
                Create task queue
              </Button>
            </div>
            {accessType === "shared" ? (
              <div className="max-h-28 max-w-md overflow-y-auto rounded-[6px] border border-line bg-white p-2 text-xs">
                <p className="mb-1 text-text-soft">Shared members</p>
                {members.map((m) => (
                  <label
                    key={m.user_id}
                    className="flex items-center gap-2 py-0.5"
                  >
                    <input
                      type="checkbox"
                      checked={createMembers.includes(m.user_id)}
                      onChange={() =>
                        toggleMember(
                          createMembers,
                          setCreateMembers,
                          m.user_id,
                        )
                      }
                    />
                    {m.full_name || m.email}
                  </label>
                ))}
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-b border-line px-5 py-3">
          <input
            className="h-9 w-56 rounded-[6px] border border-line bg-white px-3 text-sm"
            placeholder="Search queues"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
          <select
            className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
            value={createdBy}
            onChange={(e) => {
              setCreatedBy(e.target.value);
              setOffset(0);
            }}
          >
            <option value="all">Created by</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.full_name || m.email}
              </option>
            ))}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead>
              <tr className="text-text-muted">
                <th className="px-5 py-3 font-normal">Name</th>
                <th className="px-5 py-3 font-normal">Access type</th>
                <th className="px-5 py-3 font-normal">Members</th>
                <th className="px-5 py-3 font-normal">Created by</th>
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
                    No task queues yet.
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.id} className="border-t border-line">
                    <td className="px-5 py-3 font-medium">{row.name}</td>
                    <td className="px-5 py-3 capitalize text-text-muted">
                      {row.access_type}
                    </td>
                    <td className="px-5 py-3 text-text-muted">
                      {row.access_type === "shared"
                        ? (row.member_user_ids || []).length
                          ? (row.member_user_ids || [])
                              .slice(0, 3)
                              .map(memberLabel)
                              .join(", ") +
                            ((row.member_user_ids || []).length > 3
                              ? ` +${(row.member_user_ids || []).length - 3}`
                              : "")
                          : "—"
                        : "—"}
                    </td>
                    <td className="px-5 py-3 text-text-muted">
                      {row.created_by_name || "—"}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          className="text-text-soft hover:text-primary"
                          onClick={() => openEdit(row)}
                          aria-label="Edit queue"
                        >
                          <Pencil className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          className="text-text-soft hover:text-alert"
                          onClick={() => void onDelete(row.id)}
                          aria-label="Delete queue"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between border-t border-line px-5 py-3 text-xs text-text-soft">
          <span>
            {items.length} queue{items.length === 1 ? "" : "s"}
            {offset > 0 ? ` · offset ${offset}` : ""}
          </span>
          <div className="flex gap-2">
            <Button
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
            >
              Prev
            </Button>
            <Button
              variant="ghost"
              className="h-7 px-2 text-xs"
              disabled={items.length < PAGE_SIZE}
              onClick={() => setOffset((o) => o + PAGE_SIZE)}
            >
              Next
            </Button>
          </div>
        </div>
      </Panel>

      <SlideOver
        open={Boolean(editing)}
        title="Edit queue"
        onClose={() => setEditing(null)}
        footer={
          <div className="flex gap-2">
            <Button disabled={editBusy} onClick={() => void onSaveEdit()}>
              {editBusy ? "Saving…" : "Save"}
            </Button>
            <Button variant="ghost" onClick={() => setEditing(null)}>
              Cancel
            </Button>
          </div>
        }
      >
        <div className="space-y-4 text-sm">
          <label className="block space-y-1">
            <span className="text-xs text-text-soft">Name</span>
            <input
              className="h-9 w-full rounded-[6px] border border-line px-3"
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs text-text-soft">Access</span>
            <select
              className="h-9 w-full rounded-[6px] border border-line px-3"
              value={editAccess}
              onChange={(e) =>
                setEditAccess(e.target.value as "private" | "shared")
              }
            >
              <option value="private">Private</option>
              <option value="shared">Shared</option>
            </select>
          </label>
          {editAccess === "shared" ? (
            <div className="space-y-1">
              <span className="text-xs text-text-soft">Members</span>
              <div className="max-h-48 overflow-y-auto rounded-[6px] border border-line p-2">
                {members.map((m) => (
                  <label
                    key={m.user_id}
                    className="flex items-center gap-2 py-1"
                  >
                    <input
                      type="checkbox"
                      checked={editMembers.includes(m.user_id)}
                      onChange={() =>
                        toggleMember(editMembers, setEditMembers, m.user_id)
                      }
                    />
                    {m.full_name || m.email}
                  </label>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </SlideOver>
    </div>
  );
}
