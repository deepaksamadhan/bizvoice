"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronDown, X } from "lucide-react";
import type {
  TaskDuePreset,
  TaskPriority,
  TaskQueueItem,
  TaskStatus,
  TaskType,
  TenantMember,
} from "@/lib/api/crm";
import { TASK_BOARD_STATUSES } from "@/lib/api/crm";

export type TaskFilterState = {
  assignee: string;
  type: string;
  stage: string;
  queue: string;
  due: TaskDuePreset | "any";
  priority: string;
  associatedType: string;
  associatedId: string;
  associatedLabel: string;
};

export const EMPTY_TASK_FILTERS: TaskFilterState = {
  assignee: "all",
  type: "all",
  stage: "all",
  queue: "all",
  due: "any",
  priority: "all",
  associatedType: "",
  associatedId: "",
  associatedLabel: "",
};

const chipBase =
  "inline-flex h-8 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted outline-none hover:border-line";
const chipActive =
  "inline-flex h-8 items-center gap-1.5 rounded-full border border-primary bg-primary-soft px-3 text-sm font-medium text-primary outline-none";

type Props = {
  filters: TaskFilterState;
  onChange: (next: TaskFilterState) => void;
  members: TenantMember[];
  queues: TaskQueueItem[];
  moreOpen: boolean;
  onMoreOpenChange: (open: boolean) => void;
  onOpenAdvanced: () => void;
  onClearAdvanced: () => void;
  hasAdvanced: boolean;
};

function ChipSelect({
  label,
  value,
  active,
  count,
  onClear,
  children,
}: {
  label: string;
  value: string;
  active: boolean;
  count?: number;
  onClear?: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="relative inline-flex items-center">
      <label className={active ? chipActive : chipBase}>
        <span>
          {label}
          {active && count ? ` (${count})` : ""}
        </span>
        <ChevronDown className="h-3.5 w-3.5 opacity-60" />
        <select
          className="absolute inset-0 cursor-pointer opacity-0"
          value={value}
          onChange={() => {
            /* parent handles via onChange on select below */
          }}
          aria-label={label}
        >
          {children}
        </select>
      </label>
      {/* Real select overlay for a11y — use visible select styled as chip */}
      <select
        className={`absolute inset-0 cursor-pointer opacity-0 ${active ? chipActive : chipBase}`}
        value={value}
        aria-label={label}
        onChange={(e) => {
          const el = e.currentTarget;
          el.dispatchEvent(new Event("chip-change", { bubbles: true }));
        }}
        data-chip={label}
      >
        {children}
      </select>
      {active && onClear ? (
        <button
          type="button"
          className="ml-1 inline-flex h-5 w-5 items-center justify-center rounded-full text-primary hover:bg-primary-soft"
          aria-label={`Clear ${label}`}
          onClick={onClear}
        >
          <X className="h-3 w-3" />
        </button>
      ) : null}
    </div>
  );
}

/** Simpler chip: visible select with HubSpot-like pill styling */
function FilterChip({
  label,
  value,
  options,
  onChange,
  onClear,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (v: string) => void;
  onClear: () => void;
}) {
  const active = value !== "all" && value !== "any" && value !== "";
  const selected = options.find((o) => o.value === value);
  return (
    <div className="inline-flex items-center gap-0.5">
      <div className="relative">
        <span className={active ? chipActive : chipBase}>
          {active ? `${label} (1)` : label}
          {active && selected && selected.value !== "all" ? (
            <span className="max-w-[100px] truncate text-xs opacity-80">
              · {selected.label}
            </span>
          ) : null}
          <ChevronDown className="h-3.5 w-3.5 opacity-60" />
        </span>
        <select
          className="absolute inset-0 cursor-pointer opacity-0"
          value={value}
          aria-label={label}
          onChange={(e) => onChange(e.target.value)}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
      {active ? (
        <button
          type="button"
          className="inline-flex h-6 w-6 items-center justify-center rounded-full text-primary hover:bg-primary-soft"
          aria-label={`Clear ${label}`}
          onClick={onClear}
        >
          <X className="h-3.5 w-3.5" />
        </button>
      ) : null}
    </div>
  );
}

export function countActiveTaskFilters(f: TaskFilterState): number {
  let n = 0;
  if (f.assignee !== "all") n += 1;
  if (f.type !== "all") n += 1;
  if (f.stage !== "all") n += 1;
  if (f.queue !== "all") n += 1;
  if (f.due !== "any") n += 1;
  if (f.priority !== "all") n += 1;
  if (f.associatedType && f.associatedId) n += 1;
  return n;
}

export function TaskFilterBar({
  filters,
  onChange,
  members,
  queues,
  moreOpen,
  onMoreOpenChange,
  onOpenAdvanced,
  onClearAdvanced,
  hasAdvanced,
}: Props) {
  const moreRef = useRef<HTMLDivElement>(null);
  const [localMore, setLocalMore] = useState(moreOpen);

  useEffect(() => setLocalMore(moreOpen), [moreOpen]);

  useEffect(() => {
    if (!localMore) return;
    const onDoc = (e: MouseEvent) => {
      if (!moreRef.current?.contains(e.target as Node)) {
        setLocalMore(false);
        onMoreOpenChange(false);
      }
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [localMore, onMoreOpenChange]);

  const activeCount = countActiveTaskFilters(filters);
  const moreActive =
    filters.type !== "all" ||
    filters.stage !== "all" ||
    filters.due !== "any" ||
    filters.queue !== "all";

  return (
    <div className="flex flex-wrap items-center gap-2">
      <FilterChip
        label="Assigned to"
        value={filters.assignee}
        onChange={(v) => onChange({ ...filters, assignee: v })}
        onClear={() => onChange({ ...filters, assignee: "all" })}
        options={[
          { value: "all", label: "Anyone" },
          ...members.map((m) => ({
            value: m.user_id,
            label: m.full_name || m.email,
          })),
        ]}
      />

      <div className="relative" ref={moreRef}>
        <button
          type="button"
          className={moreActive || localMore ? chipActive : chipBase}
          onClick={() => {
            const next = !localMore;
            setLocalMore(next);
            onMoreOpenChange(next);
          }}
        >
          More
          <ChevronDown className="h-3.5 w-3.5 opacity-60" />
        </button>
        {localMore ? (
          <div className="absolute left-0 z-30 mt-1 flex min-w-[160px] flex-col gap-1 rounded-[8px] border border-line bg-white p-2 shadow-[var(--shadow-md)]">
            {(
              [
                {
                  key: "type" as const,
                  label: "Task type",
                  value: filters.type,
                  options: [
                    { value: "all", label: "Any type" },
                    { value: "todo", label: "To-do" },
                    { value: "call", label: "Call" },
                    { value: "email", label: "Email" },
                  ],
                  set: (v: string) => onChange({ ...filters, type: v }),
                },
                {
                  key: "stage" as const,
                  label: "Task stage",
                  value: filters.stage,
                  options: [
                    { value: "all", label: "Any stage" },
                    ...TASK_BOARD_STATUSES.map((c) => ({
                      value: c.id,
                      label: c.label,
                    })),
                  ],
                  set: (v: string) => onChange({ ...filters, stage: v }),
                },
                {
                  key: "due" as const,
                  label: "Due date",
                  value: filters.due,
                  options: [
                    { value: "any", label: "Any due date" },
                    { value: "today", label: "Today" },
                    { value: "tomorrow", label: "Tomorrow" },
                    { value: "overdue", label: "Overdue" },
                    { value: "next_7_days", label: "Next 7 days" },
                    { value: "no_due", label: "No due date" },
                  ],
                  set: (v: string) =>
                    onChange({
                      ...filters,
                      due: v as TaskFilterState["due"],
                    }),
                },
                {
                  key: "queue" as const,
                  label: "Queue",
                  value: filters.queue,
                  options: [
                    { value: "all", label: "Any queue" },
                    ...queues.map((q) => ({ value: q.id, label: q.name })),
                  ],
                  set: (v: string) => onChange({ ...filters, queue: v }),
                },
              ] as const
            ).map((row) => (
              <button
                key={row.key}
                type="button"
                className="rounded-[6px] px-2 py-1.5 text-left text-sm hover:bg-bg-muted"
                onClick={() => {
                  /* open nested select via prompt-like: cycle into chip by setting more chips visible */
                }}
              >
                <span className="mb-1 block text-xs text-text-soft">{row.label}</span>
                <select
                  className="h-8 w-full rounded-[6px] border border-line bg-white px-2 text-sm"
                  value={row.value}
                  onChange={(e) => row.set(e.target.value)}
                >
                  {row.options.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {/* Show active More filters as chips when set */}
      {filters.type !== "all" ? (
        <FilterChip
          label="Task type"
          value={filters.type}
          onChange={(v) => onChange({ ...filters, type: v })}
          onClear={() => onChange({ ...filters, type: "all" })}
          options={[
            { value: "all", label: "Any" },
            { value: "todo", label: "To-do" },
            { value: "call", label: "Call" },
            { value: "email", label: "Email" },
          ]}
        />
      ) : null}
      {filters.stage !== "all" ? (
        <FilterChip
          label="Task stage"
          value={filters.stage}
          onChange={(v) => onChange({ ...filters, stage: v })}
          onClear={() => onChange({ ...filters, stage: "all" })}
          options={[
            { value: "all", label: "Any" },
            ...TASK_BOARD_STATUSES.map((c) => ({
              value: c.id,
              label: c.label,
            })),
          ]}
        />
      ) : null}
      {filters.due !== "any" ? (
        <FilterChip
          label="Due date"
          value={filters.due}
          onChange={(v) =>
            onChange({ ...filters, due: v as TaskFilterState["due"] })
          }
          onClear={() => onChange({ ...filters, due: "any" })}
          options={[
            { value: "any", label: "Any" },
            { value: "today", label: "Today" },
            { value: "tomorrow", label: "Tomorrow" },
            { value: "overdue", label: "Overdue" },
            { value: "next_7_days", label: "Next 7 days" },
            { value: "no_due", label: "No due date" },
          ]}
        />
      ) : null}
      {filters.queue !== "all" ? (
        <FilterChip
          label="Queue"
          value={filters.queue}
          onChange={(v) => onChange({ ...filters, queue: v })}
          onClear={() => onChange({ ...filters, queue: "all" })}
          options={[
            { value: "all", label: "Any" },
            ...queues.map((q) => ({ value: q.id, label: q.name })),
          ]}
        />
      ) : null}

      {hasAdvanced ? (
        <span className={chipActive}>
          Association
          <button
            type="button"
            className="ml-1"
            aria-label="Clear association filter"
            onClick={onClearAdvanced}
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </span>
      ) : null}

      {activeCount > 0 ? (
        <button
          type="button"
          className="text-sm text-primary hover:underline"
          onClick={() => onChange({ ...EMPTY_TASK_FILTERS })}
        >
          Clear all
        </button>
      ) : null}

      <button
        type="button"
        className="text-sm text-primary hover:underline"
        onClick={onOpenAdvanced}
      >
        Advanced filters
      </button>
      {hasAdvanced ? (
        <button
          type="button"
          className="text-sm text-text-muted hover:underline"
          onClick={onClearAdvanced}
        >
          Clear advanced filters
        </button>
      ) : null}
    </div>
  );
}

// silence unused type imports used only in docs
export type _Unused = TaskPriority | TaskStatus | TaskType;
