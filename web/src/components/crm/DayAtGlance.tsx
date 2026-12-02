"use client";

import { useEffect, useState } from "react";
import {
  CalendarDays,
  CheckSquare,
  Handshake,
  LayoutDashboard,
  TrendingUp,
} from "lucide-react";

export type DayMetric = {
  label: string;
  value: string | number;
  hint?: string;
};

type TabId = "overview" | "meetings" | "tasks" | "deals" | "metrics";

type Props = {
  overview?: { meetings: number; tasks: number; activities: number };
  metrics?: DayMetric[];
  meetingsNote?: string;
  tasksNote?: string;
  dealsNote?: string;
};

const TABS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "meetings", label: "Meetings", icon: CalendarDays },
  { id: "tasks", label: "Tasks", icon: CheckSquare },
  { id: "deals", label: "Deals", icon: Handshake },
  { id: "metrics", label: "Metrics", icon: TrendingUp },
];

export function DayAtGlance({
  overview = { meetings: 0, tasks: 0, activities: 0 },
  metrics = [],
  meetingsNote = "Connect Google Calendar to see meetings here.",
  tasksNote = "No tasks due today.",
  dealsNote = "Open deals will appear here.",
}: Props) {
  const [tab, setTab] = useState<TabId>("overview");
  const [today, setToday] = useState("");

  useEffect(() => {
    setToday(
      new Date().toLocaleDateString(undefined, {
        weekday: "long",
        month: "long",
        day: "numeric",
      }),
    );
  }, []);

  return (
    <aside className="card flex h-full flex-col overflow-hidden">
      <div className="border-b border-line px-4 py-3">
        <p className="text-xs font-bold uppercase tracking-[0.12em] text-text-soft">
          Your day at a glance
        </p>
        <p className="mt-0.5 text-sm font-semibold text-text">
          {today || "\u00a0"}
        </p>
      </div>
      <div className="flex gap-0.5 overflow-x-auto border-b border-line px-2">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex shrink-0 items-center gap-1 px-2.5 py-2.5 text-xs font-semibold transition ${
                active
                  ? "border-b-2 border-primary text-primary"
                  : "text-text-muted hover:text-text"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>
      <div className="flex-1 p-4">
        {tab === "overview" ? (
          <div className="grid grid-cols-3 gap-2">
            {[
              { label: "Meetings", value: overview.meetings },
              { label: "Tasks due", value: overview.tasks },
              { label: "Activities", value: overview.activities },
            ].map((cell) => (
              <div
                key={cell.label}
                className="rounded-xl border border-line bg-bg-muted/60 px-2 py-3 text-center"
              >
                <p className="text-2xl font-extrabold text-text">{cell.value}</p>
                <p className="mt-1 text-[11px] font-semibold text-text-muted">
                  {cell.label}
                </p>
              </div>
            ))}
          </div>
        ) : null}
        {tab === "meetings" ? (
          <p className="text-sm text-text-muted">{meetingsNote}</p>
        ) : null}
        {tab === "tasks" ? (
          <p className="text-sm text-text-muted">{tasksNote}</p>
        ) : null}
        {tab === "deals" ? (
          <p className="text-sm text-text-muted">{dealsNote}</p>
        ) : null}
        {tab === "metrics" ? (
          <div className="space-y-3">
            <p className="text-xs font-bold uppercase tracking-wide text-text-soft">
              This week
            </p>
            {metrics.length ? (
              metrics.map((m) => (
                <div
                  key={m.label}
                  className="flex items-center justify-between rounded-xl border border-line px-3 py-2.5"
                >
                  <div>
                    <p className="text-sm font-semibold text-text">{m.label}</p>
                    {m.hint ? (
                      <p className="text-xs text-text-soft">{m.hint}</p>
                    ) : null}
                  </div>
                  <p className="text-xl font-extrabold text-text">{m.value}</p>
                </div>
              ))
            ) : (
              <p className="text-sm text-text-muted">No metrics yet.</p>
            )}
          </div>
        ) : null}
      </div>
    </aside>
  );
}
