"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import {
  CalendarDays,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  GripVertical,
  Handshake,
  Sparkles,
} from "lucide-react";
import { ApiError } from "@/lib/api/client";
import {
  completeGuidedAction,
  dismissGuidedAction,
  getSalesAttention,
  getSalesSummary,
  getWorkspaceLayout,
  listActivityFeed,
  listGuidedActions,
  listSequences,
  patchWorkspaceLayout,
  type ActivityFeedItem,
  type AttentionItem,
  type GuidedAction,
  type SalesSummary,
  type SequenceListItem,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

const DEFAULT_ORDER = [
  "tasks",
  "outreach",
  "suggested",
  "followups",
  "stalled",
  "pipeline",
] as const;

type CardId = (typeof DEFAULT_ORDER)[number];

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function queueHref(opts: {
  due?: string;
  task_type?: string;
  source?: string;
}) {
  const qs = new URLSearchParams();
  if (opts.due) qs.set("due", opts.due);
  if (opts.task_type) qs.set("task_type", opts.task_type);
  if (opts.source) qs.set("source", opts.source);
  const s = qs.toString();
  return s ? `/app/sales/queue?${s}` : "/app/sales/queue";
}

function SortableCard({
  id,
  collapsed,
  onToggle,
  title,
  children,
}: {
  id: string;
  collapsed: boolean;
  onToggle: () => void;
  title: React.ReactNode;
  children: React.ReactNode;
}) {
  const { attributes, listeners, setNodeRef, transform, transition } =
    useSortable({ id });
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  };
  return (
    <div
      ref={setNodeRef}
      style={style}
      className="rounded-[10px] border border-line bg-white"
    >
      <div className="flex items-center gap-2 border-b border-line px-3 py-2.5">
        <button
          type="button"
          className="cursor-grab text-text-soft hover:text-text"
          aria-label="Drag to reorder"
          {...attributes}
          {...listeners}
        >
          <GripVertical className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onToggle}
          className="flex flex-1 items-center gap-2 text-left text-sm font-semibold text-text"
        >
          {collapsed ? (
            <ChevronRight className="h-4 w-4 text-text-muted" />
          ) : (
            <ChevronDown className="h-4 w-4 text-text-muted" />
          )}
          {title}
        </button>
      </div>
      {!collapsed ? <div className="p-4">{children}</div> : null}
    </div>
  );
}

export default function SalesSummaryPage() {
  const { ready, tenantId } = useAuth();
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [attention, setAttention] = useState<AttentionItem[]>([]);
  const [guided, setGuided] = useState<GuidedAction[]>([]);
  const [sequences, setSequences] = useState<SequenceListItem[]>([]);
  const [taskFilter, setTaskFilter] = useState<
    "all" | "today" | "overdue" | "tomorrow"
  >("today");
  const [guidedCat, setGuidedCat] = useState<"all" | "deal" | "prospecting">(
    "all",
  );
  const [order, setOrder] = useState<string[]>([...DEFAULT_ORDER]);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [rightTab, setRightTab] = useState<"schedule" | "insights" | "feed">(
    "schedule",
  );
  const [error, setError] = useState<string | null>(null);
  const [todayLabel, setTodayLabel] = useState("");
  const [feedPreview, setFeedPreview] = useState<ActivityFeedItem[]>([]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
  );

  useEffect(() => {
    setTodayLabel(
      new Date().toLocaleDateString("en-US", {
        month: "long",
        day: "numeric",
      }),
    );
  }, []);

  const load = useCallback(async () => {
    try {
      const [s, a, g, layout, seq, feed] = await Promise.all([
        getSalesSummary(),
        getSalesAttention(12).catch(() => ({ items: [] as AttentionItem[] })),
        listGuidedActions({ status: "open" }).catch(() => ({
          items: [] as GuidedAction[],
        })),
        getWorkspaceLayout().catch(() => null),
        listSequences().catch(() => ({ items: [] as SequenceListItem[] })),
        listActivityFeed({ limit: 5 }).catch(() => ({
          items: [] as ActivityFeedItem[],
        })),
      ]);
      setSummary(s);
      setAttention(a.items ?? []);
      setGuided(g.items ?? []);
      setSequences(seq.items ?? []);
      setFeedPreview(feed.items ?? []);
      if (layout?.card_order?.length) setOrder(layout.card_order);
      if (layout?.collapsed_cards?.length) {
        setCollapsed(
          Object.fromEntries(layout.collapsed_cards.map((c) => [c, true])),
        );
      }
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Could not load sales summary"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const persistLayout = useCallback(
    async (nextOrder: string[], nextCollapsed: Record<string, boolean>) => {
      try {
        await patchWorkspaceLayout({
          card_order: nextOrder,
          collapsed_cards: Object.keys(nextCollapsed).filter(
            (k) => nextCollapsed[k],
          ),
        });
      } catch {
        /* layout persistence optional until API ships */
      }
    },
    [],
  );

  function onDragEnd(event: DragEndEvent) {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    setOrder((items) => {
      const oldIndex = items.indexOf(String(active.id));
      const newIndex = items.indexOf(String(over.id));
      const next = arrayMove(items, oldIndex, newIndex);
      void persistLayout(next, collapsed);
      return next;
    });
  }

  function toggleCollapse(id: string) {
    setCollapsed((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      void persistLayout(order, next);
      return next;
    });
  }

  const byType = summary?.tasks_by_type ?? {
    all:
      (summary?.tasks_due_today ?? 0) +
      (summary?.tasks_overdue ?? 0) +
      (summary?.tasks_high_priority ?? 0),
    todo: 0,
    call: 0,
    email: 0,
    linkedin: 0,
  };

  const filteredGuided = useMemo(() => {
    if (guidedCat === "all") return guided;
    return guided.filter((g) => g.category === guidedCat);
  }, [guided, guidedCat]);

  const cards: Record<CardId, React.ReactNode> = {
    tasks: (
      <SortableCard
        id="tasks"
        collapsed={!!collapsed.tasks}
        onToggle={() => toggleCollapse("tasks")}
        title={
          <span className="flex items-center gap-2">
            <CheckSquare className="h-4 w-4 text-text-muted" /> Tasks
          </span>
        }
      >
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {(
            [
              ["all", "All tasks"],
              ["today", "Due today"],
              ["overdue", "Overdue"],
              ["tomorrow", "Due tomorrow"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTaskFilter(id)}
              className={`rounded-full px-3 py-1 text-xs ${
                taskFilter === id
                  ? "bg-bg-muted font-semibold text-text"
                  : "text-text-muted hover:bg-bg-muted"
              }`}
            >
              {label}
            </button>
          ))}
          <div className="ml-auto flex gap-2">
            <Link
              href="/app/sales/tasks/views/all/list?create=1"
              className="rounded-full border border-line px-3 py-1 text-xs text-text hover:bg-bg-muted"
            >
              Create task
            </Link>
            <Link
              href={queueHref({
                due:
                  taskFilter === "all"
                    ? undefined
                    : taskFilter === "today"
                      ? "today"
                      : taskFilter,
              })}
              className="rounded-full bg-primary px-3 py-1 text-xs font-bold text-white"
            >
              Start tasks
            </Link>
          </div>
        </div>
        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {(
            [
              ["All tasks", byType.all, queueHref({})],
              [
                "High priority",
                summary?.tasks_high_priority ?? 0,
                queueHref({}),
              ],
              ["To-dos", byType.todo, queueHref({ task_type: "todo" })],
              ["Calls", byType.call, queueHref({ task_type: "call" })],
              ["Emails", byType.email, queueHref({ task_type: "email" })],
              [
                "LinkedIn",
                byType.linkedin,
                queueHref({ task_type: "linkedin" }),
              ],
            ] as const
          ).map(([label, value, href]) => (
            <Link
              key={label}
              href={href}
              className="rounded-[8px] border border-line px-3 py-2 hover:bg-bg-muted"
            >
              <p className="text-[11px] uppercase tracking-wide text-text-soft">
                {label}
              </p>
              <p className="mt-1 text-xl font-semibold text-primary">{value}</p>
            </Link>
          ))}
        </div>
        <p className="mt-3 text-xs text-text-soft">
          <Link href="/app/sales/tasks" className="text-info">
            View all
          </Link>
          {" · "}
          Due today {summary?.tasks_due_today ?? 0} · Overdue{" "}
          {summary?.tasks_overdue ?? 0} · Tomorrow{" "}
          {summary?.tasks_due_tomorrow ?? 0}
        </p>
      </SortableCard>
    ),
    outreach: (
      <SortableCard
        id="outreach"
        collapsed={!!collapsed.outreach}
        onToggle={() => toggleCollapse("outreach")}
        title="Outreach activities"
      >
        {(sequences?.length ?? 0) === 0 ? (
          <div className="text-sm text-text-muted">
            <p>Automate outreach with your contacts.</p>
            <Link
              href="/app/sales/sequences"
              className="mt-3 inline-flex text-sm font-medium text-info"
            >
              Manage sequences
            </Link>
          </div>
        ) : (
          <ul className="space-y-2">
            {sequences.slice(0, 4).map((s) => (
              <li key={s.id}>
                <Link
                  href={`/app/sales/sequences/${s.id}`}
                  className="block rounded-[8px] border border-line px-3 py-2 hover:bg-bg-muted"
                >
                  <p className="text-sm font-medium text-text">{s.name}</p>
                  <p className="text-xs text-text-soft">
                    {s.steps_count ?? s.steps?.length ?? 0} steps ·{" "}
                    {s.active_enrollments ?? 0} enrolled · {s.status}
                  </p>
                </Link>
              </li>
            ))}
            <Link
              href="/app/sales/sequences"
              className="text-xs font-medium text-info"
            >
              Manage sequences
            </Link>
          </ul>
        )}
      </SortableCard>
    ),
    suggested: (
      <SortableCard
        id="suggested"
        collapsed={!!collapsed.suggested}
        onToggle={() => toggleCollapse("suggested")}
        title={
          <span className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-text-muted" />
            Suggested tasks ({filteredGuided.length || attention.length})
          </span>
        }
      >
        <div className="mb-3 flex flex-wrap gap-2">
          {(
            [
              ["all", "All"],
              ["deal", "Deal related"],
              ["prospecting", "Prospecting related"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setGuidedCat(id)}
              className={`rounded-full px-3 py-1 text-xs ${
                guidedCat === id
                  ? "bg-bg-muted font-semibold text-text"
                  : "text-text-muted hover:bg-bg-muted"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {filteredGuided.length === 0 && attention.length === 0 ? (
          <div>
            <h5 className="text-sm font-medium text-text">
              You&apos;re all caught up on your suggested tasks.
            </h5>
            <p className="mt-1 text-xs text-text-soft">
              Recommended actions based on your recent activity to boost
              pipeline and close faster.
            </p>
            <Link
              href="/app/sales/tasks"
              className="mt-3 inline-flex text-xs font-medium text-info"
            >
              View other tasks
            </Link>
          </div>
        ) : (
          <ul className="space-y-2">
            {(filteredGuided.length ? filteredGuided : attention.map((a) => ({
              id: a.record_id,
              title: a.title,
              reason: a.reason,
              href: a.href,
              action_type: a.kind,
              status: "open",
              category: a.kind.includes("deal") ? "deal" : "prospecting",
              record_type: null,
              record_id: a.record_id,
              expires_at: null,
            }))).slice(0, 6).map((item) => (
              <li
                key={item.id}
                className="rounded-[8px] border border-line px-3 py-2"
              >
                <Link href={item.href} className="text-sm font-medium text-text">
                  {item.title}
                </Link>
                <p className="text-xs text-text-soft">{item.reason}</p>
                {"status" in item && item.status === "open" && filteredGuided.length ? (
                  <div className="mt-2 flex gap-2">
                    <button
                      type="button"
                      className="text-xs text-info"
                      onClick={() =>
                        void completeGuidedAction(item.id).then(load)
                      }
                    >
                      Complete
                    </button>
                    <button
                      type="button"
                      className="text-xs text-text-muted"
                      onClick={() =>
                        void dismissGuidedAction(item.id).then(load)
                      }
                    >
                      Dismiss
                    </button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </SortableCard>
    ),
    followups: (
      <SortableCard
        id="followups"
        collapsed={!!collapsed.followups}
        onToggle={() => toggleCollapse("followups")}
        title={
          <span className="flex items-center gap-2">
            <CalendarDays className="h-4 w-4 text-text-muted" />
            Follow up on meetings ({summary?.meeting_followups_count ?? 0})
          </span>
        }
      >
        {(summary?.meeting_followups_count ?? 0) === 0 ? (
          <div>
            <h5 className="text-sm font-medium text-text">
              You&apos;re all caught up on meetings.
            </h5>
            <p className="mt-1 text-xs text-text-soft">
              Take immediate follow-up actions after meetings to secure
              opportunities.
            </p>
            <Link
              href="/app/sales/schedule"
              className="mt-3 inline-flex text-xs font-medium text-info"
            >
              View schedule
            </Link>
          </div>
        ) : (
          <Link
            href="/app/sales/schedule?side=followups"
            className="text-sm font-medium text-info"
          >
            Review {summary?.meeting_followups_count} follow-up opportunities
          </Link>
        )}
      </SortableCard>
    ),
    stalled: (
      <SortableCard
        id="stalled"
        collapsed={!!collapsed.stalled}
        onToggle={() => toggleCollapse("stalled")}
        title={`Recently stalled Deals (${summary?.stalled_deals_count ?? 0})`}
      >
        {(summary?.stalled_deals_count ?? 0) === 0 ? (
          <div>
            <h5 className="text-sm font-medium text-text">
              You&apos;re all caught up on recently stalled deals.
            </h5>
            <p className="mt-1 text-xs text-text-soft">
              Deals that have stalled in the past 14 days will show up here so
              you can follow up before momentum is lost.
            </p>
            <Link
              href="/app/sales/deals/views/open/board"
              className="mt-3 inline-flex text-xs font-medium text-info"
            >
              View deals
            </Link>
          </div>
        ) : (
          <Link
            href="/app/sales/deals/views/open/board"
            className="text-sm font-medium text-info"
          >
            Review {summary?.stalled_deals_count} stalled deals
          </Link>
        )}
      </SortableCard>
    ),
    pipeline: (
      <SortableCard
        id="pipeline"
        collapsed={!!collapsed.pipeline}
        onToggle={() => toggleCollapse("pipeline")}
        title={
          <span className="flex items-center gap-2">
            <Handshake className="h-4 w-4 text-text-muted" /> Pipeline hygiene
          </span>
        }
      >
        <ul className="space-y-2 text-sm text-text-muted">
          <li className="flex justify-between">
            <span>Open deals</span>
            <span className="font-semibold text-text">
              {summary?.deals_open ?? 0}
            </span>
          </li>
          <li className="flex justify-between">
            <span>Missing amount</span>
            <span className="font-semibold text-text">
              {summary?.deals_missing_amount ?? 0}
            </span>
          </li>
          <li className="flex justify-between">
            <Link
              href="/app/sales/companies/views/all/list"
              className="text-info"
            >
              Unowned companies
            </Link>
            <span className="font-semibold text-text">
              {summary?.unowned_companies ?? 0}
            </span>
          </li>
          <li className="flex justify-between">
            <span>Unowned contacts</span>
            <span className="font-semibold text-text">
              {summary?.unowned_contacts ?? 0}
            </span>
          </li>
        </ul>
      </SortableCard>
    ),
  };

  return (
    <div className="grid gap-4 p-5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="space-y-4">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <DndContext
          sensors={sensors}
          collisionDetection={closestCenter}
          onDragEnd={onDragEnd}
        >
          <SortableContext items={order} strategy={verticalListSortingStrategy}>
            <div className="space-y-4">
              {order.map((id) => (
                <div key={id}>{cards[id as CardId] ?? null}</div>
              ))}
            </div>
          </SortableContext>
        </DndContext>
      </div>

      <aside className="rounded-[10px] border border-line bg-white">
        <div className="flex border-b border-line">
          {(
            [
              ["schedule", "Schedule"],
              ["insights", "Insights"],
              ["feed", "Feed"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setRightTab(id)}
              className={`flex-1 px-3 py-2.5 text-sm ${
                rightTab === id
                  ? "border-b-2 border-text font-semibold text-text"
                  : "text-text-muted"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="p-4">
          {rightTab === "schedule" ? (
            <div>
              <h2 className="mb-2 text-sm font-semibold text-text">
                Today{todayLabel ? `, ${todayLabel}` : ""}
              </h2>
              {(summary?.upcoming_meetings?.length ?? 0) === 0 ? (
                <p className="text-sm text-text-soft">
                  No upcoming meetings.{" "}
                  <Link href="/app/sales/schedule" className="text-info">
                    View schedule
                  </Link>
                </p>
              ) : (
                <ul className="space-y-2">
                  {summary?.upcoming_meetings.map((m) => (
                    <li
                      key={m.id}
                      className="rounded-[8px] border border-line px-3 py-2 text-sm"
                    >
                      <p className="font-medium text-text">{m.title}</p>
                      <p className="text-xs text-text-soft">
                        {m.starts_at
                          ? new Date(m.starts_at).toLocaleString()
                          : "—"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}
          {rightTab === "insights" ? (
            <div className="space-y-3 text-sm">
              <p className="font-semibold text-text">Your activities</p>
              <ul className="space-y-2 text-text-muted">
                <li className="flex justify-between">
                  <span>Meetings today</span>
                  <span className="font-semibold text-text">
                    {summary?.meetings_today ?? 0}
                  </span>
                </li>
                <li className="flex justify-between">
                  <span>Activities today</span>
                  <span className="font-semibold text-text">
                    {summary?.activities_today ?? 0}
                  </span>
                </li>
                <li className="flex justify-between">
                  <span>Tasks due today</span>
                  <span className="font-semibold text-text">
                    {summary?.tasks_due_today ?? 0}
                  </span>
                </li>
              </ul>
              <Link href="/app/sales/insights" className="text-xs text-info">
                Open Insights
              </Link>
            </div>
          ) : null}
          {rightTab === "feed" ? (
            <div className="text-sm">
              {feedPreview.length === 0 ? (
                <p className="text-text-muted">
                  Recent CRM activity appears in the Feed tab.
                </p>
              ) : (
                <ul className="space-y-2">
                  {feedPreview.map((item) => (
                    <li
                      key={item.id}
                      className="rounded-[8px] border border-line px-2 py-1.5 text-xs"
                    >
                      <p className="font-medium text-text">
                        {item.subject || item.activity_type}
                      </p>
                      <p className="text-text-soft">
                        {item.contact.full_name || item.contact.email || "Contact"}
                        {item.occurred_at
                          ? ` · ${new Date(item.occurred_at).toLocaleDateString()}`
                          : ""}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
              <Link
                href="/app/sales/activity"
                className="mt-2 inline-flex text-xs font-medium text-info"
              >
                Open Feed
              </Link>
            </div>
          ) : null}
        </div>
        <div className="border-t border-line px-4 py-3">
          <Link
            href="/app/agent-hub"
            className="text-xs font-medium text-info"
          >
            Prospecting agent · Agent Hub
          </Link>
        </div>
      </aside>
    </div>
  );
}
