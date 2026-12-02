"use client";

import { useEffect, useRef } from "react";
import type { TaskSortKey } from "@/lib/api/crm";

export const TASK_SORT_OPTIONS: { id: TaskSortKey; label: string }[] = [
  { id: "due_at", label: "Due date" },
  { id: "created", label: "Created at" },
  { id: "updated", label: "Last modified at" },
  { id: "title", label: "Task title" },
  { id: "priority", label: "Priority" },
  { id: "status", label: "Task stage" },
  { id: "task_type", label: "Task type" },
  { id: "assignee", label: "Assigned to" },
  { id: "queue", label: "Queue" },
];

type Props = {
  open: boolean;
  onClose: () => void;
  sortBy: TaskSortKey;
  sortDir: "asc" | "desc";
  onChange: (sortBy: TaskSortKey, sortDir: "asc" | "desc") => void;
};

export function TaskSortPopover({
  open,
  onClose,
  sortBy,
  sortDir,
  onChange,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) onClose();
    };
    // Defer so the opening click does not immediately close the popover.
    const t = window.setTimeout(() => {
      document.addEventListener("mousedown", onDoc);
    }, 0);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener("mousedown", onDoc);
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      ref={ref}
      className="absolute right-0 z-30 mt-1 w-72 rounded-[8px] border border-line bg-white p-3 shadow-[var(--shadow-md)]"
    >
      <h3 className="mb-2 text-sm font-medium text-text">Sort by</h3>
      <select
        className="h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm"
        value={sortBy}
        onChange={(e) => onChange(e.target.value as TaskSortKey, sortDir)}
      >
        {TASK_SORT_OPTIONS.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
      <div className="mt-3 flex gap-2">
        <button
          type="button"
          className={`h-8 flex-1 rounded-full border text-sm ${
            sortDir === "desc"
              ? "border-primary bg-primary-soft font-medium text-primary"
              : "border-line text-text-muted"
          }`}
          onClick={() => onChange(sortBy, "desc")}
        >
          Most recent
        </button>
        <button
          type="button"
          className={`h-8 flex-1 rounded-full border text-sm ${
            sortDir === "asc"
              ? "border-primary bg-primary-soft font-medium text-primary"
              : "border-line text-text-muted"
          }`}
          onClick={() => onChange(sortBy, "asc")}
        >
          Oldest
        </button>
      </div>
    </div>
  );
}
