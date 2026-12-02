"use client";

import { ChevronDown, ChevronUp, Loader2, PhoneCall, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui";
import type { TaskPriority, TaskType } from "@/lib/api/crm";
import { fromLocalInput, toLocalInput } from "@/lib/crm/format";

export type ComposerType = "note" | "email" | "call" | "task" | "meeting";

export type ComposerHandlers = {
  onNote: (body: string) => Promise<void>;
  onEmail: (v: { to: string; subject: string; body: string; openMailApp: boolean }) => Promise<void>;
  onLogCall: (v: { outcome: string; direction: string; body: string }) => Promise<void>;
  onDial?: () => Promise<void>;
  onTask: (v: {
    title: string;
    body?: string;
    due_at?: string;
    priority: TaskPriority;
    task_type?: TaskType;
    assignee_user_id?: string;
  }) => Promise<void>;
  onMeeting: (v: {
    title: string;
    starts_at: string;
    ends_at?: string;
    description?: string;
  }) => Promise<void>;
};

type Props = ComposerHandlers & {
  type: ComposerType | null;
  onClose: () => void;
  recordName: string;
  /** Extra associated records the activity is logged against (primary company, deals). */
  associatedCount?: number;
  defaultEmail?: string | null;
  phone?: string | null;
  dialBusy?: boolean;
  dialNotice?: string | null;
  members?: { user_id: string; label: string }[];
  /** Prefill for the email body (e.g. from Catch-up "Create an email"). */
  emailDraft?: { subject?: string; body?: string } | null;
};

const TITLES: Record<ComposerType, string> = {
  note: "Note",
  email: "Email",
  call: "Call",
  task: "Task",
  meeting: "Meeting",
};

const CALL_OUTCOMES = ["connected", "left_voicemail", "no_answer", "busy", "wrong_number"];

const fieldClass =
  "mt-1 w-full rounded-[6px] border border-line-strong bg-white px-3 py-2 text-sm text-text outline-none focus:border-primary focus:ring-2 focus:ring-primary/15";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-xs text-text-muted">
      {label}
      {children}
    </label>
  );
}

function nextQuarterHour(): Date {
  const d = new Date();
  d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15, 0, 0);
  return d;
}

/** Floating bottom-right composer, one form per activity type. */
export function ActivityComposerDock(props: Props) {
  if (!props.type) return null;
  const draftKey = `${props.type}-${props.emailDraft?.subject ?? ""}-${props.emailDraft?.body ?? ""}`;
  return <ComposerForm key={draftKey} {...props} type={props.type} />;
}

function ComposerForm(props: Props & { type: ComposerType }) {
  const { type, onClose, recordName, associatedCount = 0 } = props;
  const [minimised, setMinimised] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [text, setText] = useState(type === "email" ? props.emailDraft?.body ?? "" : "");
  const [subject, setSubject] = useState(props.emailDraft?.subject ?? "");
  const [to, setTo] = useState(props.defaultEmail ?? "");
  const [outcome, setOutcome] = useState("connected");
  const [direction, setDirection] = useState("outbound");
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [taskType, setTaskType] = useState<TaskType>("todo");
  const [assignee, setAssignee] = useState("");
  const [start, setStart] = useState(() => toLocalInput(nextQuarterHour()));
  const [end, setEnd] = useState(() =>
    toLocalInput(new Date(nextQuarterHour().getTime() + 30 * 60_000)),
  );

  async function run(fn: () => Promise<void>) {
    setSaving(true);
    setError(null);
    try {
      await fn();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  const canSave =
    type === "note"
      ? text.trim().length > 0
      : type === "email"
        ? subject.trim().length > 0 || text.trim().length > 0
        : type === "task" || type === "meeting"
          ? title.trim().length > 0
          : true;

  function submit(openMailApp = false) {
    if (type === "note") return run(() => props.onNote(text.trim()));
    if (type === "email")
      return run(() =>
        props.onEmail({ to: to.trim(), subject: subject.trim(), body: text.trim(), openMailApp }),
      );
    if (type === "call")
      return run(() => props.onLogCall({ outcome, direction, body: text.trim() }));
    if (type === "task")
      return run(() =>
        props.onTask({
          title: title.trim(),
          body: text.trim() || undefined,
          due_at: fromLocalInput(due),
          priority,
          task_type: taskType,
          assignee_user_id: assignee || undefined,
        }),
      );
    const startsAt = fromLocalInput(start);
    if (!startsAt) {
      setError("Pick a start time");
      return;
    }
    return run(() =>
      props.onMeeting({
        title: title.trim(),
        starts_at: startsAt,
        ends_at: fromLocalInput(end),
        description: text.trim() || undefined,
      }),
    );
  }

  return (
    <div className="fixed right-6 bottom-0 z-50 w-[min(520px,calc(100vw-2rem))] overflow-hidden rounded-t-[6px] border border-line bg-white shadow-[0_-4px_24px_rgba(20,20,20,0.18)]">
      <header className="flex items-center gap-2 bg-[#00494B] px-4 py-2.5 text-white">
        <span className="flex-1 text-sm">{TITLES[type]}</span>
        <button
          type="button"
          onClick={() => setMinimised((v) => !v)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-full hover:bg-white/15"
          aria-label={minimised ? "Expand composer" : "Minimise composer"}
        >
          {minimised ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={onClose}
          className="inline-flex h-7 w-7 items-center justify-center rounded-full hover:bg-white/15"
          aria-label="Close composer"
        >
          <X className="h-4 w-4" />
        </button>
      </header>

      {minimised ? null : (
        <div className="max-h-[70vh] overflow-y-auto">
          <p className="border-b border-line px-4 py-2 text-xs text-text-muted">
            For <span className="text-text">{recordName}</span>
            {associatedCount > 0
              ? ` and ${associatedCount} record${associatedCount === 1 ? "" : "s"}`
              : ""}
          </p>

          <div className="space-y-3 px-4 py-3">
            {type === "email" ? (
              <>
                <Field label="To">
                  <input className={fieldClass} value={to} onChange={(e) => setTo(e.target.value)} />
                </Field>
                <Field label="Subject">
                  <input
                    className={fieldClass}
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                  />
                </Field>
              </>
            ) : null}

            {type === "call" ? (
              <>
                {props.onDial ? (
                  <div className="flex items-center justify-between gap-3 rounded-[6px] bg-bg-muted px-3 py-2.5">
                    <div className="min-w-0 text-sm">
                      <div className="text-text">{props.phone || "No phone number"}</div>
                      {props.dialNotice ? (
                        <div className="truncate text-xs text-text-muted">{props.dialNotice}</div>
                      ) : (
                        <div className="text-xs text-text-muted">AI agent places the call</div>
                      )}
                    </div>
                    <Button
                      disabled={!props.phone || props.dialBusy}
                      onClick={() => void props.onDial?.()}
                    >
                      {props.dialBusy ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <PhoneCall className="h-4 w-4" />
                      )}
                      Dial now
                    </Button>
                  </div>
                ) : null}
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Outcome">
                    <select
                      className={fieldClass}
                      value={outcome}
                      onChange={(e) => setOutcome(e.target.value)}
                    >
                      {CALL_OUTCOMES.map((o) => (
                        <option key={o} value={o}>
                          {o.replace(/_/g, " ")}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Direction">
                    <select
                      className={fieldClass}
                      value={direction}
                      onChange={(e) => setDirection(e.target.value)}
                    >
                      <option value="outbound">Outbound</option>
                      <option value="inbound">Inbound</option>
                    </select>
                  </Field>
                </div>
              </>
            ) : null}

            {type === "task" || type === "meeting" ? (
              <Field label={type === "task" ? "Task title" : "Meeting title"}>
                <input
                  className={fieldClass}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  autoFocus
                />
              </Field>
            ) : null}

            {type === "task" ? (
              <div className="grid grid-cols-2 gap-3">
                <Field label="Type">
                  <select
                    className={fieldClass}
                    value={taskType}
                    onChange={(e) => setTaskType(e.target.value as TaskType)}
                  >
                    <option value="todo">To-do</option>
                    <option value="call">Call</option>
                    <option value="email">Email</option>
                  </select>
                </Field>
                <Field label="Due date">
                  <input
                    type="datetime-local"
                    className={fieldClass}
                    value={due}
                    onChange={(e) => setDue(e.target.value)}
                  />
                </Field>
                <Field label="Priority">
                  <select
                    className={fieldClass}
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as TaskPriority)}
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </Field>
                {props.members?.length ? (
                  <Field label="Assigned to">
                    <select
                      className={fieldClass}
                      value={assignee}
                      onChange={(e) => setAssignee(e.target.value)}
                    >
                      <option value="">Me</option>
                      {props.members.map((m) => (
                        <option key={m.user_id} value={m.user_id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                ) : null}
              </div>
            ) : null}

            {type === "meeting" ? (
              <div className="grid grid-cols-2 gap-3">
                <Field label="Start">
                  <input
                    type="datetime-local"
                    className={fieldClass}
                    value={start}
                    onChange={(e) => setStart(e.target.value)}
                  />
                </Field>
                <Field label="End">
                  <input
                    type="datetime-local"
                    className={fieldClass}
                    value={end}
                    onChange={(e) => setEnd(e.target.value)}
                  />
                </Field>
              </div>
            ) : null}

            <Field
              label={
                type === "note"
                  ? "Note"
                  : type === "email"
                    ? "Body"
                    : type === "call"
                      ? "Call notes"
                      : type === "task"
                        ? "Notes"
                        : "Description"
              }
            >
              <textarea
                className={`${fieldClass} min-h-[120px] resize-y`}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={type === "note" ? "Start typing to leave a note…" : undefined}
                autoFocus={type === "note"}
              />
            </Field>

            {error ? <p className="text-xs text-alert">{error}</p> : null}
          </div>

          <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-4 py-3">
            {type === "email" ? (
              <Button
                variant="secondary"
                disabled={saving || !canSave || !to.trim()}
                onClick={() => void submit(true)}
              >
                Open in mail app
              </Button>
            ) : null}
            <Button disabled={saving || !canSave} onClick={() => void submit(false)}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {type === "note"
                ? "Create note"
                : type === "email"
                  ? "Log email"
                  : type === "call"
                    ? "Log call"
                    : type === "task"
                      ? "Create task"
                      : "Book meeting"}
            </Button>
          </footer>
        </div>
      )}
    </div>
  );
}
