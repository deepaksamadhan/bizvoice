"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Phone, Mail, CalendarDays, CheckSquare } from "lucide-react";
import { ApiError } from "@/lib/api/client";
import {
  listCompanies,
  listContacts,
  listTasks,
  updateTask,
  type CrmTaskItem,
  type TaskType,
  type TaskView,
} from "@/lib/api/crm";
import { getSalesQueue, type QueueItem } from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function hintIcon(hint: QueueItem["action_hint"]) {
  if (hint === "call") return Phone;
  if (hint === "email") return Mail;
  if (hint === "meeting") return CalendarDays;
  return CheckSquare;
}

export default function QueueClient() {
  const { ready, tenantId } = useAuth();
  const search = useSearchParams();
  const source = search.get("source") || "tasks";
  const taskType = search.get("task_type") || "";
  const due = search.get("due") || "";

  const [items, setItems] = useState<QueueItem[]>([]);
  const [index, setIndex] = useState(0);
  const [autoOpen, setAutoOpen] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [followUpPrompt, setFollowUpPrompt] = useState(false);
  const [composerOpen, setComposerOpen] = useState(false);
  const [dialerOpen, setDialerOpen] = useState(false);
  const [emailBody, setEmailBody] = useState("");
  const [associateOpen, setAssociateOpen] = useState(false);
  const [assocTab, setAssocTab] = useState<"contact" | "company">("contact");
  const [assocQ, setAssocQ] = useState("");
  const [assocResults, setAssocResults] = useState<
    { id: string; label: string }[]
  >([]);
  const [assocBusy, setAssocBusy] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [localNote, setLocalNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await getSalesQueue({
        source: source || undefined,
        task_type: taskType || undefined,
        due: due || undefined,
      });
      setItems(res.items ?? []);
      setIndex(0);
      setError(null);
    } catch {
      try {
        const view: TaskView =
          due === "overdue"
            ? "overdue"
            : due === "today"
              ? "due_today"
              : "all";
        const typedType = (["todo", "call", "email"] as const).includes(
          taskType as TaskType,
        )
          ? (taskType as TaskType)
          : undefined;
        const tasks = await listTasks({
          view,
          task_type: typedType,
          limit: 50,
        });
        const mapped: QueueItem[] = (tasks.items ?? []).map(
          (t: CrmTaskItem) => ({
            id: t.id,
            kind: "task",
            title: t.title,
            task_type: t.task_type,
            due_at: t.due_at,
            status: t.status,
            href: `/app/sales/tasks`,
            action_hint:
              t.task_type === "call"
                ? "call"
                : t.task_type === "email"
                  ? "email"
                  : "general",
            contact: t.contact_id
              ? {
                  id: t.contact_id,
                  name: t.contact_name ?? null,
                  email: null,
                  phone: null,
                }
              : null,
            company: null,
          }),
        );
        setItems(mapped);
        setIndex(0);
        setError(null);
      } catch (err) {
        setItems([]);
        setError(errMessage(err, "Could not load queue"));
      }
    }
  }, [source, taskType, due]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const current = items[index] ?? null;
  const needsAssociation =
    !!current &&
    !current.contact &&
    !current.company &&
    current.kind === "task";

  useEffect(() => {
    if (needsAssociation) setAssociateOpen(true);
  }, [needsAssociation, current?.id]);

  useEffect(() => {
    if (!autoOpen || !current) return;
    setComposerOpen(current.action_hint === "email");
    setDialerOpen(current.action_hint === "call");
  }, [autoOpen, current]);

  const Icon = useMemo(
    () => hintIcon(current?.action_hint ?? "general"),
    [current?.action_hint],
  );

  const contactEmail =
    current?.contact?.email || "prospect@example.com";
  const contactPhone = current?.contact?.phone || "";

  async function markComplete() {
    if (!current) return;
    try {
      if (current.kind === "task") {
        await updateTask(current.id, { status: "completed" });
      }
      setFollowUpPrompt(true);
      setItems((prev) => prev.filter((x) => x.id !== current.id));
      setIndex(0);
    } catch (err) {
      setError(errMessage(err, "Could not complete item"));
    }
  }

  async function logCallOutcome(
    note: "Completed" | "No answer" | "Left voicemail",
  ) {
    if (!current || current.kind !== "task") return;
    try {
      await updateTask(current.id, {
        status: note === "Completed" ? "completed" : "in_progress",
        body: `[Call outcome] ${note}`,
      });
      if (note === "Completed") {
        setItems((prev) => prev.filter((x) => x.id !== current.id));
        setIndex(0);
        setFollowUpPrompt(true);
      }
    } catch (err) {
      setError(errMessage(err, "Could not log outcome"));
    }
  }

  async function bulkCompleteRemaining() {
    setBulkBusy(true);
    try {
      const tasks = items.filter((i) => i.kind === "task");
      await Promise.all(
        tasks.map((t) => updateTask(t.id, { status: "completed" })),
      );
      setItems([]);
      setIndex(0);
    } catch (err) {
      setError(errMessage(err, "Bulk complete failed"));
    } finally {
      setBulkBusy(false);
    }
  }

  async function searchAssociations() {
    setAssocBusy(true);
    try {
      if (assocTab === "contact") {
        const res = await listContacts({ q: assocQ, limit: 12 });
        setAssocResults(
          (res.items ?? []).map((c) => ({
            id: c.id,
            label: c.full_name || c.email || c.phone_e164 || c.id,
          })),
        );
      } else {
        const res = await listCompanies({ q: assocQ, limit: 12 });
        setAssocResults(
          (res.items ?? []).map((c) => ({
            id: c.id,
            label: c.name || c.id,
          })),
        );
      }
    } catch {
      setAssocResults([]);
    } finally {
      setAssocBusy(false);
    }
  }

  async function confirmAssociation(recordId: string) {
    if (!current || current.kind !== "task") return;
    try {
      if (assocTab === "contact") {
        await updateTask(current.id, {
          contact_id: recordId,
          associations: [{ object_type: "contact", object_id: recordId }],
        });
        setItems((prev) =>
          prev.map((x) =>
            x.id === current.id
              ? {
                  ...x,
                  contact: {
                    id: recordId,
                    name:
                      assocResults.find((r) => r.id === recordId)?.label ??
                      null,
                    email: null,
                    phone: null,
                  },
                }
              : x,
          ),
        );
      } else {
        await updateTask(current.id, {
          associations: [{ object_type: "company", object_id: recordId }],
        });
        setItems((prev) =>
          prev.map((x) =>
            x.id === current.id
              ? {
                  ...x,
                  company: {
                    id: recordId,
                    name:
                      assocResults.find((r) => r.id === recordId)?.label ??
                      null,
                  },
                }
              : x,
          ),
        );
      }
      setAssociateOpen(false);
      setLocalNote(null);
    } catch {
      setLocalNote(
        `Associated ${assocTab} ${recordId} (pending API sync) — continuing.`,
      );
      setAssociateOpen(false);
    }
  }

  function copyEmailBody() {
    void navigator.clipboard.writeText(emailBody);
  }

  const mailto = `mailto:${encodeURIComponent(contactEmail)}?subject=${encodeURIComponent(current?.title || "Follow up")}&body=${encodeURIComponent(emailBody)}`;

  return (
    <div className="flex h-[calc(100vh-11rem)] min-h-[480px] flex-col border-t border-line bg-bg-muted lg:flex-row">
      <aside className="flex w-full flex-col border-b border-line bg-white lg:w-72 lg:border-b-0 lg:border-r">
        <div className="space-y-2 border-b border-line p-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-text-soft">
            Prospecting queue
          </p>
          <div className="flex flex-wrap gap-1">
            {(
              [
                ["tasks", "Tasks"],
                ["guided", "Suggested"],
                ["sequence", "Sequences"],
              ] as const
            ).map(([id, label]) => (
              <Link
                key={id}
                href={`/app/sales/queue?source=${id}${taskType ? `&task_type=${taskType}` : ""}${due ? `&due=${due}` : ""}`}
                className={`rounded-full px-2.5 py-1 text-xs ${
                  source === id
                    ? "bg-bg-muted font-semibold text-text"
                    : "text-text-muted hover:bg-bg-muted"
                }`}
              >
                {label}
              </Link>
            ))}
          </div>
          <label className="flex items-center gap-2 text-xs text-text-muted">
            <input
              type="checkbox"
              checked={autoOpen}
              onChange={(e) => setAutoOpen(e.target.checked)}
            />
            Auto-open action
          </label>
          <div className="flex flex-wrap gap-2 pt-1">
            <Link
              href="/app/sales/tasks/views/all/list"
              className="text-xs text-info"
            >
              Exit to Tasks
            </Link>
            <Link href="/app/sales/sequences" className="text-xs text-info">
              Open sequences
            </Link>
          </div>
        </div>
        <ul className="flex-1 overflow-auto">
          {items.map((item, i) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => setIndex(i)}
                className={`block w-full border-b border-line px-3 py-2.5 text-left hover:bg-bg-muted ${
                  i === index ? "bg-bg-muted" : ""
                }`}
              >
                <p className="text-sm font-medium text-text">{item.title}</p>
                <p className="text-[11px] text-text-soft">
                  {item.task_type || item.kind}
                  {item.due_at
                    ? ` · ${new Date(item.due_at).toLocaleString()}`
                    : ""}
                </p>
              </button>
            </li>
          ))}
          {!items.length ? (
            <li className="px-3 py-8 text-center text-sm text-text-soft">
              Queue empty
            </li>
          ) : null}
        </ul>
        {items.length > 1 ? (
          <div className="border-t border-line p-3">
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => void bulkCompleteRemaining()}
              className="w-full rounded-full border border-line px-3 py-2 text-xs font-semibold text-text disabled:opacity-50"
            >
              {bulkBusy ? "Completing…" : "Bulk complete remaining"}
            </button>
          </div>
        ) : null}
      </aside>

      <section className="flex min-w-0 flex-1 flex-col bg-white">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <div className="flex items-center gap-2">
            <Icon className="h-4 w-4 text-text-muted" />
            <h2 className="text-sm font-semibold text-text">
              {current?.title || "No action selected"}
            </h2>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!current}
              onClick={() => void markComplete()}
              className="rounded-full bg-primary px-3 py-1.5 text-xs font-bold text-white disabled:opacity-40"
            >
              Complete
            </button>
            <Link
              href="/app/sales/tasks/views/all/list"
              className="rounded-full border border-line px-3 py-1.5 text-xs text-text"
            >
              Return to tasks
            </Link>
          </div>
        </div>

        {error ? (
          <p className="m-4 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}
        {localNote ? (
          <p className="mx-4 mt-2 text-xs text-text-muted">{localNote}</p>
        ) : null}

        <div className="flex-1 overflow-auto p-4">
          {!current ? (
            <p className="text-sm text-text-soft">
              Select an item from the queue, or{" "}
              <Link href="/app/sales" className="text-info">
                return to Summary
              </Link>
              .
            </p>
          ) : (
            <div className="space-y-4">
              {needsAssociation ? (
                <button
                  type="button"
                  onClick={() => setAssociateOpen(true)}
                  className="rounded-[10px] border border-dashed border-line px-4 py-3 text-left text-sm text-info"
                >
                  Associate a contact or company for full context
                </button>
              ) : null}

              {composerOpen || current.action_hint === "email" ? (
                <div className="rounded-[10px] border border-line p-4">
                  <p className="mb-2 text-sm font-semibold text-text">
                    Email composer
                  </p>
                  <p className="mb-3 text-xs text-text-soft">
                    To: {contactEmail}
                  </p>
                  <textarea
                    className="h-32 w-full rounded-[8px] border border-line px-3 py-2 text-sm"
                    placeholder="Write outreach…"
                    value={emailBody}
                    onChange={(e) => setEmailBody(e.target.value)}
                  />
                  <div className="mt-3 flex flex-wrap gap-2">
                    <a
                      href={mailto}
                      className="rounded-full bg-primary px-4 py-2 text-xs font-bold text-white"
                    >
                      Open in mail client
                    </a>
                    <button
                      type="button"
                      onClick={copyEmailBody}
                      className="rounded-full border border-line px-4 py-2 text-xs"
                    >
                      Copy body
                    </button>
                  </div>
                </div>
              ) : null}

              {dialerOpen || current.action_hint === "call" ? (
                <div className="rounded-[10px] border border-line p-4">
                  <p className="mb-2 text-sm font-semibold text-text">
                    Call / dialer
                  </p>
                  <p className="mb-3 text-xs text-text-soft">
                    Number: {contactPhone || "Add phone on contact record"}
                  </p>
                  {contactPhone ? (
                    <a
                      href={`tel:${contactPhone}`}
                      className="mb-3 inline-flex rounded-full bg-primary px-4 py-2 text-xs font-bold text-white"
                    >
                      Dial {contactPhone}
                    </a>
                  ) : null}
                  <div className="flex flex-wrap gap-2">
                    {(
                      ["Completed", "No answer", "Left voicemail"] as const
                    ).map((label) => (
                      <button
                        key={label}
                        type="button"
                        onClick={() => void logCallOutcome(label)}
                        className="rounded-full border border-line px-3 py-1.5 text-xs hover:bg-bg-muted"
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {current.action_hint === "meeting" ? (
                <Link
                  href="/app/sales/schedule"
                  className="inline-flex text-sm text-info"
                >
                  Open Schedule for meeting prep
                </Link>
              ) : null}

              {current.action_hint === "general" ? (
                <p className="text-sm text-text-muted">
                  General task — mark complete when done, or edit in Tasks.
                </p>
              ) : null}
            </div>
          )}
        </div>

        {followUpPrompt ? (
          <div className="border-t border-line bg-bg-muted px-4 py-3 text-sm">
            Create a follow-up task?{" "}
            <Link
              href="/app/sales/tasks/views/all/list?create=1"
              className="font-medium text-info"
            >
              Create task
            </Link>
            <button
              type="button"
              className="ml-3 text-text-muted"
              onClick={() => setFollowUpPrompt(false)}
            >
              Dismiss
            </button>
          </div>
        ) : null}
      </section>

      <aside className="hidden w-80 border-l border-line bg-white p-4 xl:block">
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-text-soft">
          Record preview
        </p>
        {current?.contact ? (
          <div className="space-y-1 text-sm">
            <p className="font-medium text-text">
              {current.contact.name || "Contact"}
            </p>
            <p className="text-text-soft">{current.contact.email || "—"}</p>
            <p className="text-text-soft">{current.contact.phone || "—"}</p>
            <Link
              href={`/app/contacts/${current.contact.id}`}
              className="text-xs text-info"
            >
              Open contact
            </Link>
          </div>
        ) : current?.company ? (
          <div className="space-y-1 text-sm">
            <p className="font-medium text-text">{current.company.name}</p>
            <Link
              href={`/app/sales/companies/views/all/list`}
              className="text-xs text-info"
            >
              Open company
            </Link>
          </div>
        ) : (
          <p className="text-sm text-text-soft">
            Associate this task with a contact or company for full context.
          </p>
        )}
        <div className="mt-6 space-y-2 text-xs text-text-muted">
          <Link href="/app/agent-hub" className="text-info">
            Prospecting agent
          </Link>
        </div>
      </aside>

      {associateOpen && current ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md rounded-[12px] border border-line bg-white p-5 shadow-lg">
            <h3 className="text-sm font-semibold text-text">Associate record</h3>
            <div className="mt-3 flex gap-2">
              {(["contact", "company"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => {
                    setAssocTab(tab);
                    setAssocResults([]);
                  }}
                  className={`rounded-full px-3 py-1 text-xs ${
                    assocTab === tab
                      ? "bg-bg-muted font-semibold"
                      : "text-text-muted"
                  }`}
                >
                  {tab === "contact" ? "Contact" : "Company"}
                </button>
              ))}
            </div>
            <form
              className="mt-3 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void searchAssociations();
              }}
            >
              <input
                className="flex-1 rounded-[8px] border border-line px-3 py-2 text-sm"
                placeholder={`Search ${assocTab === "contact" ? "contacts" : "companies"}`}
                value={assocQ}
                onChange={(e) => setAssocQ(e.target.value)}
              />
              <button
                type="submit"
                disabled={assocBusy}
                className="rounded-full border border-line px-3 py-2 text-xs"
              >
                Search
              </button>
            </form>
            <ul className="mt-3 max-h-48 space-y-1 overflow-auto">
              {assocResults.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => void confirmAssociation(r.id)}
                    className="w-full rounded-[6px] border border-line px-3 py-2 text-left text-sm hover:bg-bg-muted"
                  >
                    {r.label}
                  </button>
                </li>
              ))}
            </ul>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                className="rounded-full border border-line px-4 py-2 text-sm"
                onClick={() => setAssociateOpen(false)}
              >
                Skip for now
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}