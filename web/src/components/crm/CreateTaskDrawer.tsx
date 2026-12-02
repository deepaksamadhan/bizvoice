"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, X } from "lucide-react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  createTask,
  listCompanies,
  listContacts,
  listTaskQueues,
  listTenantMembers,
  updateTask,
  type CompanyItem,
  type ContactItem,
  type CrmTaskItem,
  type TaskAssociation,
  type TaskPriority,
  type TaskQueueItem,
  type TaskStatus,
  type TaskType,
  type TenantMember,
} from "@/lib/api/crm";
import { listDeals, listLeads, type DealItem, type LeadItem } from "@/lib/api/sales";

export type TaskDraft = {
  title: string;
  body: string;
  due_at: string;
  status: Exclude<TaskStatus, "open">;
  priority: TaskPriority;
  task_type: TaskType;
  assignee_user_id: string;
  queue_id: string;
  reminder_at: string;
  repeat_active: boolean;
  repeat_interval: number;
  repeat_unit: "daily" | "weekly" | "monthly" | "yearly";
  associations: TaskAssociation[];
};

export const EMPTY_TASK_DRAFT: TaskDraft = {
  title: "",
  body: "",
  due_at: "",
  status: "not_started",
  priority: "medium",
  task_type: "todo",
  assignee_user_id: "",
  queue_id: "",
  reminder_at: "",
  repeat_active: false,
  repeat_interval: 1,
  repeat_unit: "weekly",
  associations: [],
};

function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fromLocalInput(value: string): string | undefined {
  if (!value) return undefined;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return undefined;
  return d.toISOString();
}

export function duePresetIso(preset: string): string {
  const d = new Date();
  d.setHours(8, 0, 0, 0);
  if (preset === "today") return d.toISOString();
  if (preset === "tomorrow") {
    d.setDate(d.getDate() + 1);
    return d.toISOString();
  }
  let added = 0;
  while (added < 3) {
    d.setDate(d.getDate() + 1);
    const day = d.getDay();
    if (day !== 0 && day !== 6) added += 1;
  }
  return d.toISOString();
}

export function taskToDraft(task: CrmTaskItem): TaskDraft {
  return {
    title: task.title,
    body: task.body || "",
    due_at: toLocalInput(task.due_at),
    status: (task.status === "open" ? "not_started" : task.status) as Exclude<
      TaskStatus,
      "open"
    >,
    priority: task.priority,
    task_type: task.task_type,
    assignee_user_id: task.assignee_user_id || "",
    queue_id: task.queue_id || "",
    reminder_at: toLocalInput(task.reminder_at),
    repeat_active: Boolean(task.repeat_active),
    repeat_interval: task.repeat_interval || 1,
    repeat_unit:
      (task.repeat_unit as TaskDraft["repeat_unit"]) || "weekly",
    associations: task.associations || [],
  };
}

type Props = {
  open: boolean;
  onClose: () => void;
  editing?: CrmTaskItem | null;
  draft: TaskDraft;
  onDraftChange: (next: TaskDraft) => void;
  tenantId: string | null;
  initialAssociations?: TaskAssociation[];
  onSaved: (opts: { addAnother: boolean }) => void;
  onError: (message: string) => void;
};

const fieldClass =
  "mt-1.5 h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm outline-none transition focus:border-line-strong";

const labelClass = "mb-0 block text-sm font-medium text-text";

function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { id: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="mt-1.5 inline-flex w-full overflow-hidden rounded-[6px] border border-line bg-white">
      {options.map((opt) => {
        const active = opt.id === value;
        return (
          <button
            key={opt.id}
            type="button"
            onClick={() => onChange(opt.id)}
            className={`h-9 flex-1 px-2 text-sm transition ${
              active
                ? "bg-primary-soft font-medium text-primary"
                : "text-text-muted hover:bg-bg-muted"
            }`}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

export function CreateTaskDrawer({
  open,
  onClose,
  editing,
  draft,
  onDraftChange,
  tenantId,
  initialAssociations,
  onSaved,
  onError,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [queues, setQueues] = useState<TaskQueueItem[]>([]);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [leads, setLeads] = useState<LeadItem[]>([]);
  const [assocType, setAssocType] =
    useState<TaskAssociation["object_type"]>("contact");
  const [assocQ, setAssocQ] = useState("");

  useEffect(() => {
    if (!open) return;
    setLocalError(null);
    void (async () => {
      const [m, q, c, co, d, l] = await Promise.all([
        tenantId
          ? listTenantMembers(tenantId).catch(() => ({
              items: [] as TenantMember[],
            }))
          : Promise.resolve({ items: [] as TenantMember[] }),
        listTaskQueues({ limit: 200 }).catch(() => ({
          items: [] as TaskQueueItem[],
        })),
        listContacts({ limit: 200 }).catch(() => ({
          items: [] as ContactItem[],
        })),
        listCompanies().catch(() => ({ items: [] as CompanyItem[] })),
        listDeals().catch(() => ({ items: [] as DealItem[] })),
        listLeads().catch(() => ({ items: [] as LeadItem[] })),
      ]);
      setMembers(m.items ?? []);
      setQueues(q.items ?? []);
      setContacts(c.items ?? []);
      setCompanies(co.items ?? []);
      setDeals(d.items ?? []);
      setLeads(l.items ?? []);
    })();
  }, [open, tenantId]);

  useEffect(() => {
    if (!open || editing || !initialAssociations?.length) return;
    if (draft.associations.length) return;
    onDraftChange({ ...draft, associations: initialAssociations });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, editing, initialAssociations]);

  const assocChoices = useMemo(() => {
    const needle = assocQ.trim().toLowerCase();
    if (assocType === "contact") {
      return contacts
        .filter((c) => {
          const hay = `${c.full_name || ""} ${c.email || ""}`.toLowerCase();
          return !needle || hay.includes(needle);
        })
        .slice(0, 8)
        .map((c) => ({
          id: c.id,
          label: c.full_name || c.email || c.id,
          sub: c.email || c.phone_e164 || undefined,
        }));
    }
    if (assocType === "company") {
      return companies
        .filter((c) => !needle || c.name.toLowerCase().includes(needle))
        .slice(0, 8)
        .map((c) => ({
          id: c.id,
          label: c.name,
          sub: c.domain || undefined,
        }));
    }
    if (assocType === "deal") {
      return deals
        .filter((d) => !needle || d.name.toLowerCase().includes(needle))
        .slice(0, 8)
        .map((d) => ({ id: d.id, label: d.name, sub: undefined as string | undefined }));
    }
    return leads
      .filter((l) => !needle || l.title.toLowerCase().includes(needle))
      .slice(0, 8)
      .map((l) => ({
        id: l.id,
        label: l.title,
        sub: undefined as string | undefined,
      }));
  }, [assocType, assocQ, contacts, companies, deals, leads]);

  function addAssociation(id: string, label: string) {
    if (
      draft.associations.some(
        (a) => a.object_type === assocType && a.object_id === id,
      )
    ) {
      return;
    }
    onDraftChange({
      ...draft,
      associations: [
        ...draft.associations,
        { object_type: assocType, object_id: id, label },
      ],
    });
    setAssocQ("");
  }

  function removeAssociation(objectType: string, objectId: string) {
    onDraftChange({
      ...draft,
      associations: draft.associations.filter(
        (a) => !(a.object_type === objectType && a.object_id === objectId),
      ),
    });
  }

  function activeDuePreset(): string | null {
    const presets = ["today", "tomorrow", "business3"] as const;
    for (const key of presets) {
      if (draft.due_at === toLocalInput(duePresetIso(key))) return key;
    }
    return null;
  }

  async function save(addAnother: boolean) {
    setLocalError(null);
    if (!draft.title.trim()) {
      setLocalError("Enter a task title to continue.");
      return;
    }
    if (!draft.due_at) {
      setLocalError("Choose a due date.");
      return;
    }
    setBusy(true);
    try {
      const due = fromLocalInput(draft.due_at);
      const reminder = fromLocalInput(draft.reminder_at);
      const associations = draft.associations.map((a) => ({
        object_type: a.object_type,
        object_id: a.object_id,
      }));
      const payload = {
        title: draft.title.trim(),
        body: draft.body.trim() || undefined,
        due_at: due,
        status: draft.status,
        priority: draft.priority,
        task_type: draft.task_type,
        assignee_user_id: draft.assignee_user_id || undefined,
        queue_id: draft.queue_id || undefined,
        reminder_at: reminder,
        repeat_active: draft.repeat_active,
        repeat_interval: draft.repeat_active ? draft.repeat_interval : undefined,
        repeat_unit: draft.repeat_active ? draft.repeat_unit : undefined,
        associations,
      };
      if (editing) {
        await updateTask(editing.id, {
          ...payload,
          body: draft.body.trim() || null,
          clear_due_at: !due,
          clear_assignee: !draft.assignee_user_id,
          clear_queue: !draft.queue_id,
          clear_reminder: !reminder,
        });
      } else {
        await createTask(payload);
      }
      onSaved({ addAnother });
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Save failed";
      setLocalError(msg);
      onError(msg);
    } finally {
      setBusy(false);
    }
  }

  const duePreset = activeDuePreset();

  return (
    <SlideOver
      open={open}
      title={editing ? "Edit task" : "Create task"}
      onClose={onClose}
      widthClass="max-w-md"
      footer={
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={busy} onClick={() => void save(false)}>
            {busy ? "Saving…" : editing ? "Save" : "Create task"}
          </Button>
          {!editing ? (
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => void save(true)}
            >
              Create and add another
            </Button>
          ) : null}
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
        </div>
      }
    >
      <div className="space-y-5 pb-2">
        {localError ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {localError}
          </p>
        ) : null}

        <p className="text-sm text-text-muted">
          Add a title and due date. Associations are optional.
        </p>

        <label className="block">
          <span className={labelClass}>Title *</span>
          <input
            className={fieldClass}
            value={draft.title}
            onChange={(e) => onDraftChange({ ...draft, title: e.target.value })}
            placeholder="What needs to be done?"
            autoFocus
          />
        </label>

        <div>
          <span className={labelClass}>Due date *</span>
          <div className="mt-1.5 flex flex-wrap gap-2">
            {(
              [
                ["today", "Today"],
                ["tomorrow", "Tomorrow"],
                ["business3", "In 3 business days"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`h-8 rounded-full border px-3 text-xs transition ${
                  duePreset === key
                    ? "border-primary bg-primary-soft font-medium text-primary"
                    : "border-line text-text-muted hover:border-line-strong"
                }`}
                onClick={() =>
                  onDraftChange({
                    ...draft,
                    due_at: toLocalInput(duePresetIso(key)),
                  })
                }
              >
                {label}
              </button>
            ))}
          </div>
          <input
            type="datetime-local"
            className={fieldClass}
            value={draft.due_at}
            onChange={(e) =>
              onDraftChange({ ...draft, due_at: e.target.value })
            }
          />
        </div>

        <label className="flex cursor-pointer items-center gap-2.5 text-sm text-text">
          <input
            type="checkbox"
            className="h-4 w-4 rounded border-line accent-[var(--primary)]"
            checked={draft.repeat_active}
            onChange={(e) =>
              onDraftChange({ ...draft, repeat_active: e.target.checked })
            }
          />
          Set to repeat
        </label>
        {draft.repeat_active ? (
          <div className="grid grid-cols-2 gap-3 rounded-[8px] border border-line bg-bg-muted/40 p-3">
            <label className="block">
              <span className="text-xs text-text-muted">Every</span>
              <input
                type="number"
                min={1}
                className={fieldClass}
                value={draft.repeat_interval}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    repeat_interval: Math.max(1, Number(e.target.value) || 1),
                  })
                }
              />
            </label>
            <label className="block">
              <span className="text-xs text-text-muted">Unit</span>
              <select
                className={fieldClass}
                value={draft.repeat_unit}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    repeat_unit: e.target.value as TaskDraft["repeat_unit"],
                  })
                }
              >
                <option value="daily">Day</option>
                <option value="weekly">Week</option>
                <option value="monthly">Month</option>
                <option value="yearly">Year</option>
              </select>
            </label>
          </div>
        ) : null}

        <div>
          <span className={labelClass}>Task type *</span>
          <Segmented
            value={draft.task_type}
            onChange={(task_type) => onDraftChange({ ...draft, task_type })}
            options={[
              { id: "todo", label: "To-do" },
              { id: "call", label: "Call" },
              { id: "email", label: "Email" },
            ]}
          />
        </div>

        <label className="block">
          <span className={labelClass}>Assigned to</span>
          <select
            className={fieldClass}
            value={draft.assignee_user_id}
            onChange={(e) =>
              onDraftChange({ ...draft, assignee_user_id: e.target.value })
            }
          >
            <option value="">Unassigned</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.full_name || m.email}
              </option>
            ))}
          </select>
        </label>

        <div>
          <div className="flex items-baseline justify-between gap-2">
            <span className={labelClass}>
              Associated with {draft.associations.length} record
              {draft.associations.length === 1 ? "" : "s"}
            </span>
          </div>
          {!draft.associations.length ? (
            <p className="mt-1 text-xs text-text-soft">
              Optional — link a contact, company, deal, or lead.
            </p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {draft.associations.map((a) => (
                <span
                  key={`${a.object_type}:${a.object_id}`}
                  className="inline-flex items-center gap-1 rounded-full border border-line bg-bg-muted px-2.5 py-1 text-xs text-text"
                >
                  <span className="capitalize text-text-soft">
                    {a.object_type}
                  </span>
                  <span className="max-w-[140px] truncate">
                    {a.label || a.object_id.slice(0, 8)}
                  </span>
                  <button
                    type="button"
                    className="ml-0.5 text-text-soft hover:text-text"
                    aria-label="Remove association"
                    onClick={() =>
                      removeAssociation(a.object_type, a.object_id)
                    }
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="mt-2 inline-flex overflow-hidden rounded-[6px] border border-line bg-white">
            {(
              [
                ["contact", "Contact"],
                ["company", "Company"],
                ["deal", "Deal"],
                ["lead", "Lead"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setAssocType(id);
                  setAssocQ("");
                }}
                className={`h-8 px-2.5 text-xs transition ${
                  assocType === id
                    ? "bg-bg-muted font-medium text-text"
                    : "text-text-muted hover:bg-bg-muted/60"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <input
            className={fieldClass}
            placeholder={`Search ${assocType}s…`}
            value={assocQ}
            onChange={(e) => setAssocQ(e.target.value)}
          />

          {assocChoices.length > 0 ? (
            <ul className="mt-1.5 max-h-40 overflow-y-auto rounded-[6px] border border-line bg-white">
              {assocChoices.map((c) => {
                const selected = draft.associations.some(
                  (a) =>
                    a.object_type === assocType && a.object_id === c.id,
                );
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      disabled={selected}
                      onClick={() => addAssociation(c.id, c.label)}
                      className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-bg-muted disabled:opacity-50"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium text-text">
                          {c.label}
                        </span>
                        {c.sub ? (
                          <span className="block truncate text-xs text-text-soft">
                            {c.sub}
                          </span>
                        ) : null}
                      </span>
                      {selected ? (
                        <Check className="h-3.5 w-3.5 shrink-0 text-primary" />
                      ) : (
                        <span className="text-xs text-primary">Add</span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : assocQ.trim() ? (
            <p className="mt-1.5 text-xs text-text-soft">No matches.</p>
          ) : null}
        </div>

        <div>
          <span className={labelClass}>Priority</span>
          <Segmented
            value={draft.priority}
            onChange={(priority) => onDraftChange({ ...draft, priority })}
            options={[
              { id: "low", label: "Low" },
              { id: "medium", label: "Medium" },
              { id: "high", label: "High" },
            ]}
          />
        </div>

        <label className="block">
          <span className={labelClass}>Notes</span>
          <textarea
            className="mt-1.5 min-h-[88px] w-full rounded-[6px] border border-line bg-white px-3 py-2 text-sm outline-none focus:border-line-strong"
            value={draft.body}
            onChange={(e) => onDraftChange({ ...draft, body: e.target.value })}
            placeholder="Add details for this task…"
          />
        </label>

        <button
          type="button"
          className="text-sm font-medium text-info hover:underline"
          onClick={() => setMoreOpen((o) => !o)}
        >
          {moreOpen ? "Hide" : "Show"} queue, reminder & stage
        </button>

        {moreOpen ? (
          <div className="space-y-4 rounded-[8px] border border-line bg-bg-muted/30 p-3">
            <label className="block">
              <span className={labelClass}>Queue</span>
              <select
                className={fieldClass}
                value={draft.queue_id}
                onChange={(e) =>
                  onDraftChange({ ...draft, queue_id: e.target.value })
                }
              >
                <option value="">No queue</option>
                {queues.map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className={labelClass}>Reminder</span>
              <input
                type="datetime-local"
                className={fieldClass}
                value={draft.reminder_at}
                onChange={(e) =>
                  onDraftChange({ ...draft, reminder_at: e.target.value })
                }
              />
            </label>

            {!editing ? (
              <label className="block">
                <span className={labelClass}>Stage</span>
                <select
                  className={fieldClass}
                  value={draft.status}
                  onChange={(e) =>
                    onDraftChange({
                      ...draft,
                      status: e.target.value as Exclude<TaskStatus, "open">,
                    })
                  }
                >
                  <option value="not_started">Not started</option>
                  <option value="in_progress">In progress</option>
                  <option value="waiting">Waiting</option>
                  <option value="completed">Completed</option>
                  <option value="deferred">Deferred</option>
                </select>
              </label>
            ) : null}
          </div>
        ) : null}
      </div>
    </SlideOver>
  );
}
