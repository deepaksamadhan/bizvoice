"use client";

import { useMemo, useState, type ReactNode } from "react";
import { Search } from "lucide-react";
import { StatusPill } from "@/components/StatusPill";

export type ActivityFeedItem = {
  id: string;
  kind: string;
  activity_type: string;
  subject?: string | null;
  body?: string | null;
  occurred_at?: string | null;
};

type Props = {
  items: ActivityFeedItem[];
  title?: string;
  tabs?: Array<{ id: string; label: string }>;
  activeTab?: string;
  onTabChange?: (id: string) => void;
  onAddNote?: (text: string) => Promise<void> | void;
  noteBusy?: boolean;
  emptyLabel?: string;
  headerExtra?: ReactNode;
  children?: ReactNode;
};

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function typeTone(
  type: string,
): "success" | "info" | "warn" | "violet" | "muted" {
  const t = type.toLowerCase();
  if (t.includes("call")) return "info";
  if (t.includes("note")) return "violet";
  if (t.includes("email")) return "success";
  if (t.includes("task") || t.includes("meeting")) return "warn";
  return "muted";
}

export function RecordActivityFeed({
  items,
  title = "Activities",
  tabs,
  activeTab,
  onTabChange,
  onAddNote,
  noteBusy = false,
  emptyLabel = "No activity yet.",
  headerExtra,
  children,
}: Props) {
  const [filter, setFilter] = useState("all");
  const [q, setQ] = useState("");
  const [note, setNote] = useState("");

  const filters = useMemo(() => {
    const set = new Set<string>(["all"]);
    for (const item of items) {
      const t = (item.activity_type || item.kind || "other").toLowerCase();
      set.add(t);
    }
    return Array.from(set);
  }, [items]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((item) => {
      const t = (item.activity_type || item.kind || "").toLowerCase();
      if (filter !== "all" && t !== filter) return false;
      if (!query) return true;
      return (
        (item.subject || "").toLowerCase().includes(query) ||
        (item.body || "").toLowerCase().includes(query) ||
        t.includes(query)
      );
    });
  }, [items, filter, q]);

  return (
    <div className="card overflow-hidden p-0">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <div className="flex items-center gap-3">
          {tabs?.length ? (
            <div className="flex gap-1">
              {tabs.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onTabChange?.(tab.id)}
                  className={`rounded-lg px-3 py-1.5 text-sm font-bold ${
                    activeTab === tab.id
                      ? "bg-primary text-white"
                      : "text-text-muted hover:bg-bg-muted"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          ) : (
            <h2 className="text-sm font-bold text-text">{title}</h2>
          )}
        </div>
        {headerExtra}
      </div>

      {onAddNote ? (
        <div className="flex flex-wrap gap-2 border-b border-line px-4 py-3">
          <input
            className="h-10 min-w-[200px] flex-1 rounded-xl border border-line px-3 text-sm"
            placeholder="Leave a note…"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && note.trim()) {
                void Promise.resolve(onAddNote(note.trim())).then(() =>
                  setNote(""),
                );
              }
            }}
          />
          <button
            type="button"
            disabled={noteBusy || !note.trim()}
            onClick={() => {
              if (!note.trim()) return;
              void Promise.resolve(onAddNote(note.trim())).then(() =>
                setNote(""),
              );
            }}
            className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-40"
          >
            Note
          </button>
        </div>
      ) : null}

      {!children ? (
        <>
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2">
            {filters.map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={`rounded-full px-2.5 py-1 text-[11px] font-bold capitalize ${
                  filter === f
                    ? "bg-primary/10 text-primary"
                    : "text-text-muted hover:bg-bg-muted"
                }`}
              >
                {f === "all" ? "All activities" : f}
              </button>
            ))}
          </div>
          <div className="relative border-b border-line px-4 py-2">
            <Search className="pointer-events-none absolute top-1/2 left-6 h-3.5 w-3.5 -translate-y-1/2 text-text-soft" />
            <input
              className="h-9 w-full rounded-lg border border-line bg-bg-muted/50 pr-3 pl-8 text-sm outline-none focus:bg-white"
              placeholder="Search activities"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="max-h-[70vh] space-y-2 overflow-y-auto px-4 py-3">
            {filtered.length === 0 ? (
              <p className="py-10 text-center text-sm text-text-muted">
                {emptyLabel}
              </p>
            ) : (
              filtered.map((item) => (
                <article
                  key={`${item.kind}-${item.id}`}
                  className="rounded-2xl border border-line bg-white px-3 py-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <StatusPill tone={typeTone(item.activity_type || item.kind)}>
                      {item.activity_type || item.kind}
                    </StatusPill>
                    <span className="text-[11px] text-text-soft">
                      {formatWhen(item.occurred_at)}
                    </span>
                  </div>
                  <h3 className="mt-1.5 text-sm font-bold text-text">
                    {item.subject || item.activity_type || "Activity"}
                  </h3>
                  {item.body ? (
                    <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-text-muted">
                      {item.body}
                    </p>
                  ) : null}
                </article>
              ))
            )}
          </div>
        </>
      ) : (
        <div className="px-4 py-3">{children}</div>
      )}
    </div>
  );
}
