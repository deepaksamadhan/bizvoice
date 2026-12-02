"use client";

import {
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  Circle,
  Filter,
  Loader2,
  Mail,
  MessageSquare,
  Phone,
  Search,
  Settings2,
  StickyNote,
  CheckSquare,
} from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { Button } from "@/components/ui";
import type { CrmTaskItem, TimelineCategory, TimelineItem } from "@/lib/api/crm";
import { formatDuration, formatWhen, labelize, monthLabel } from "@/lib/crm/format";
import { ActionMenu } from "./ActionMenu";
import { CallRecordingPlayer, CallTranscript, type RecordCall } from "./RecordCallsPanel";
import { RecordTabs } from "./RecordTabs";

export type TimelineFilter = "all" | "note" | "email" | "call" | "task" | "meeting";

const SUB_TABS: { id: TimelineFilter; label: string }[] = [
  { id: "all", label: "All activities" },
  { id: "note", label: "Notes" },
  { id: "email", label: "Emails" },
  { id: "call", label: "Calls" },
  { id: "task", label: "Tasks" },
  { id: "meeting", label: "Meetings" },
];

const ALL_CATEGORIES: TimelineCategory[] = [
  "note",
  "email",
  "call",
  "task",
  "meeting",
  "message",
  "system",
];

const ICONS: Record<TimelineCategory, ReactNode> = {
  note: <StickyNote className="h-4 w-4" />,
  email: <Mail className="h-4 w-4" />,
  call: <Phone className="h-4 w-4" />,
  task: <CheckSquare className="h-4 w-4" />,
  meeting: <CalendarDays className="h-4 w-4" />,
  message: <MessageSquare className="h-4 w-4" />,
  system: <Settings2 className="h-4 w-4" />,
};

const TYPE_LABEL: Record<TimelineCategory, string> = {
  note: "Note",
  email: "Logged email",
  call: "Call",
  task: "Task",
  meeting: "Meeting",
  message: "Message",
  system: "Activity",
};

type Props = {
  items: TimelineItem[];
  counts: Partial<Record<TimelineCategory, number>>;
  total: number;
  filter: TimelineFilter;
  onFilterChange: (f: TimelineFilter) => void;
  loading?: boolean;
  hasMore: boolean;
  loadingMore?: boolean;
  onLoadMore: () => void;
  onEdit: (item: TimelineItem, patch: { subject: string | null; body: string | null }) => Promise<void>;
  onDelete: (item: TimelineItem) => Promise<void>;
  tasks: CrmTaskItem[];
  onToggleTask: (task: CrmTaskItem) => void;
  callsById: Record<string, RecordCall>;
  onRefreshCalls?: () => void;
};

function categoryOf(item: TimelineItem): TimelineCategory {
  return (item.category as TimelineCategory | undefined) ?? "system";
}

function EntryCard({
  item,
  collapsed,
  task,
  call,
  onToggleTask,
  onEdit,
  onDelete,
  onRefreshCalls,
}: {
  item: TimelineItem;
  collapsed: boolean;
  task?: CrmTaskItem;
  call?: RecordCall;
  onToggleTask: (task: CrmTaskItem) => void;
  onEdit: Props["onEdit"];
  onDelete: Props["onDelete"];
  onRefreshCalls?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(item.subject ?? "");
  const [body, setBody] = useState(item.body ?? "");
  const [saving, setSaving] = useState(false);
  const cat = categoryOf(item);
  const meta = item.metadata ?? {};
  const expanded = open && !collapsed;
  const isSystem = cat === "system";

  async function save() {
    setSaving(true);
    try {
      await onEdit(item, { subject: subject.trim() || null, body: body.trim() || null });
      setEditing(false);
    } finally {
      setSaving(false);
    }
  }

  if (isSystem) {
    return (
      <div className="flex items-start gap-3 px-1 py-2 text-sm">
        <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-bg-muted text-text-muted">
          {ICONS.system}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-text">{item.subject || labelize(item.activity_type)}</p>
          {item.body ? <p className="text-xs text-text-muted">{item.body}</p> : null}
        </div>
        <time className="shrink-0 text-xs text-text-muted">{formatWhen(item.occurred_at)}</time>
      </div>
    );
  }

  const outcome = typeof meta.call_outcome === "string" ? meta.call_outcome : null;
  const emailTo = typeof meta.email_to === "string" ? meta.email_to : null;
  const duration = typeof meta.duration_sec === "number" ? meta.duration_sec : null;
  const recordingAvailable = Boolean(meta.recording_play_url);

  return (
    <article className="card p-4">
      <header className="flex items-start gap-2">
        <span className="mt-0.5 text-text-muted">{ICONS[cat]}</span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 text-sm">
            <span className="text-text">{TYPE_LABEL[cat]}</span>
            {item.kind === "voice_call" ? (
              <span className="text-xs text-text-muted">AI voice call</span>
            ) : null}
          </div>
        </div>
        <time className="shrink-0 text-xs text-text-muted">{formatWhen(item.occurred_at)}</time>
        {item.editable ? (
          <ActionMenu
            trigger="dots"
            label="Activity actions"
            items={[
              { id: "edit", label: "Edit", onSelect: () => setEditing(true) },
              {
                id: "delete",
                label: "Delete",
                danger: true,
                onSelect: () => {
                  if (window.confirm("Delete this activity?")) void onDelete(item);
                },
              },
            ]}
          />
        ) : null}
      </header>

      {editing ? (
        <div className="mt-3 space-y-2">
          <input
            className="w-full rounded-[6px] border border-line-strong px-3 py-2 text-sm outline-none focus:border-primary"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Subject"
          />
          <textarea
            className="min-h-[96px] w-full rounded-[6px] border border-line-strong px-3 py-2 text-sm outline-none focus:border-primary"
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditing(false)}>
              Cancel
            </Button>
            <Button disabled={saving} onClick={() => void save()}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Save
            </Button>
          </div>
        </div>
      ) : (
        <div className="mt-2 pl-6">
          <div className="flex items-start gap-2">
            {task ? (
              <button
                type="button"
                onClick={() => onToggleTask(task)}
                className="mt-0.5 text-text-muted hover:text-primary"
                aria-label={task.status === "completed" ? "Reopen task" : "Complete task"}
              >
                {task.status === "completed" ? (
                  <CheckCircle2 className="h-4 w-4 text-green" />
                ) : (
                  <Circle className="h-4 w-4" />
                )}
              </button>
            ) : null}
            <p
              className={`text-sm text-text ${task?.status === "completed" ? "line-through text-text-muted" : ""}`}
            >
              {item.subject || TYPE_LABEL[cat]}
            </p>
          </div>
          {emailTo || outcome || duration != null ? (
            <p className="mt-1 text-xs text-text-muted">
              {emailTo ? `To ${emailTo}` : null}
              {outcome ? `Outcome: ${labelize(outcome)}` : null}
              {duration != null ? ` · ${formatDuration(duration)}` : null}
            </p>
          ) : null}
          {item.body ? (
            <p
              className={`mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-text-muted ${
                expanded ? "" : "line-clamp-3"
              }`}
            >
              {item.body}
            </p>
          ) : null}

          {expanded && item.kind === "voice_call" ? (
            <div className="mt-3 space-y-3">
              <CallRecordingPlayer
                callId={item.id}
                available={recordingAvailable}
                onRetry={onRefreshCalls}
              />
              {call?.messages?.length ? (
                <div className="max-h-72 overflow-y-auto rounded-[6px] bg-[#f7f9fc] p-3">
                  <CallTranscript messages={call.messages} />
                </div>
              ) : null}
            </div>
          ) : null}

          {item.body || item.kind === "voice_call" ? (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              className="mt-2 text-sm text-primary hover:underline"
            >
              {expanded ? "Hide details" : "View details"}
            </button>
          ) : null}
        </div>
      )}
    </article>
  );
}

/** HubSpot activity timeline: sub-tabs, search, type filter, month groups, paging. */
export function ActivityTimeline({
  items,
  counts,
  total,
  filter,
  onFilterChange,
  loading,
  hasMore,
  loadingMore,
  onLoadMore,
  onEdit,
  onDelete,
  tasks,
  onToggleTask,
  callsById,
  onRefreshCalls,
}: Props) {
  const [query, setQuery] = useState("");
  const [types, setTypes] = useState<Set<TimelineCategory>>(() => new Set(ALL_CATEGORIES));
  const [filterOpen, setFilterOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const tasksById = useMemo(() => Object.fromEntries(tasks.map((t) => [t.id, t])), [tasks]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (filter === "all" && !types.has(categoryOf(item))) return false;
      if (!q) return true;
      return `${item.subject ?? ""} ${item.body ?? ""}`.toLowerCase().includes(q);
    });
  }, [items, query, types, filter]);

  const groups = useMemo(() => {
    const out: { month: string; items: TimelineItem[] }[] = [];
    for (const item of shown) {
      const month = monthLabel(item.occurred_at);
      const last = out[out.length - 1];
      if (last?.month === month) last.items.push(item);
      else out.push({ month, items: [item] });
    }
    return out;
  }, [shown]);

  const tabTotal = filter === "all" ? total : counts[filter] ?? 0;

  return (
    <div className="space-y-3">
      <RecordTabs
        size="sm"
        tabs={SUB_TABS.map((t) => ({
          id: t.id,
          label: t.label,
          count: t.id === "all" ? undefined : counts[t.id] ?? 0,
        }))}
        active={filter}
        onChange={(id) => onFilterChange(id as TimelineFilter)}
      />

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted" />
          <input
            className="h-9 w-full rounded-full border border-line-strong bg-white pr-3 pl-9 text-sm outline-none focus:border-primary"
            placeholder="Search activities"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        {filter === "all" ? (
          <div className="relative">
            <Button variant="secondary" onClick={() => setFilterOpen((v) => !v)}>
              <Filter className="h-4 w-4" />
              Filter activity ({types.size}/{ALL_CATEGORIES.length})
            </Button>
            {filterOpen ? (
              <div className="absolute top-full right-0 z-40 mt-1 w-52 rounded-[6px] border border-line bg-white p-2 shadow-[var(--shadow)]">
                {ALL_CATEGORIES.map((c) => (
                  <label
                    key={c}
                    className="flex cursor-pointer items-center gap-2 rounded-[6px] px-1 py-1.5 text-sm text-text hover:bg-bg-muted"
                  >
                    <input
                      type="checkbox"
                      className="accent-[var(--primary)]"
                      checked={types.has(c)}
                      onChange={() =>
                        setTypes((prev) => {
                          const next = new Set(prev);
                          if (next.has(c)) next.delete(c);
                          else next.add(c);
                          return next;
                        })
                      }
                    />
                    {c === "system" ? "System events" : labelize(c) + "s"}
                  </label>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => setCollapsed((v) => !v)}
          className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
        >
          <ChevronDown className={`h-4 w-4 transition ${collapsed ? "-rotate-90" : ""}`} />
          {collapsed ? "Expand all" : "Collapse all"}
        </button>
      </div>

      <p className="text-xs text-text-muted">
        Activity ({shown.length}/{tabTotal})
      </p>

      {loading ? (
        <p className="flex items-center gap-2 py-8 text-sm text-text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading activity…
        </p>
      ) : groups.length === 0 ? (
        <div className="card px-4 py-10 text-center text-sm text-text-muted">
          No activities match. Use Note, Email, Call, Task or Meeting to log one.
        </div>
      ) : (
        groups.map((g) => (
          <section key={g.month} className="space-y-2">
            <h3 className="pt-2 text-sm text-text">{g.month}</h3>
            {g.items.map((item) => {
              const taskId = typeof item.metadata?.task_id === "string" ? item.metadata.task_id : null;
              return (
                <EntryCard
                  key={`${item.kind}-${item.id}`}
                  item={item}
                  collapsed={collapsed}
                  task={taskId ? tasksById[taskId] : undefined}
                  call={item.kind === "voice_call" ? callsById[item.id] : undefined}
                  onToggleTask={onToggleTask}
                  onEdit={onEdit}
                  onDelete={onDelete}
                  onRefreshCalls={onRefreshCalls}
                />
              );
            })}
          </section>
        ))
      )}

      {hasMore ? (
        <div className="flex justify-center pt-2">
          <Button variant="secondary" disabled={loadingMore} onClick={onLoadMore}>
            {loadingMore ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            See more activities
          </Button>
        </div>
      ) : null}
    </div>
  );
}
