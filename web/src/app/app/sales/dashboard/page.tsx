"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError } from "@/lib/api/client";
import { listTasks, type CrmTaskItem } from "@/lib/api/crm";
import { listDeals, type DealItem } from "@/lib/api/sales";
import {
  getSalesInsights,
  listTargetAccounts,
  type SalesInsights,
  type TargetAccount,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

const WIDGET_STORAGE_KEY = "bizvoice.sales.dashboard.widgets";

type WidgetId = "insights" | "open_deals" | "due_tasks" | "target_accounts";

const ALL_WIDGETS: { id: WidgetId; label: string }[] = [
  { id: "insights", label: "Insights KPI strip" },
  { id: "open_deals", label: "Open deals" },
  { id: "due_tasks", label: "Due today tasks" },
  { id: "target_accounts", label: "Target accounts" },
];

const DEFAULT_WIDGETS: WidgetId[] = [
  "insights",
  "open_deals",
  "due_tasks",
  "target_accounts",
];

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function loadWidgetPrefs(): WidgetId[] {
  if (typeof window === "undefined") return DEFAULT_WIDGETS;
  try {
    const raw = localStorage.getItem(WIDGET_STORAGE_KEY);
    if (!raw) return DEFAULT_WIDGETS;
    const parsed = JSON.parse(raw) as WidgetId[];
    return parsed.length ? parsed : DEFAULT_WIDGETS;
  } catch {
    return DEFAULT_WIDGETS;
  }
}

export default function SalesDashboardPage() {
  const { ready, tenantId } = useAuth();
  const [widgets, setWidgets] = useState<WidgetId[]>(DEFAULT_WIDGETS);
  const [modalOpen, setModalOpen] = useState(false);
  const [insights, setInsights] = useState<SalesInsights | null>(null);
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [tasks, setTasks] = useState<CrmTaskItem[]>([]);
  const [targets, setTargets] = useState<TargetAccount[]>([]);
  const [targetTotal, setTargetTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    setWidgets(loadWidgetPrefs());
  }, []);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const [ins, dealRes, taskRes, targetRes] = await Promise.all([
        getSalesInsights().catch(() => null),
        listDeals({ status: "open", limit: 8 }),
        listTasks({ view: "due_today", limit: 8 }),
        listTargetAccounts(),
      ]);
      setInsights(ins);
      setDeals(dealRes.items ?? []);
      setTasks(taskRes.items ?? []);
      setTargets(targetRes.items ?? []);
      setTargetTotal(targetRes.total ?? targetRes.items?.length ?? 0);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Could not load dashboard"));
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const enabled = useMemo(() => new Set(widgets), [widgets]);

  function toggleWidget(id: WidgetId) {
    setWidgets((prev) => {
      const next = prev.includes(id)
        ? prev.filter((w) => w !== id)
        : [...prev, id];
      const ordered = ALL_WIDGETS.map((w) => w.id).filter((w) =>
        next.includes(w),
      );
      localStorage.setItem(WIDGET_STORAGE_KEY, JSON.stringify(ordered));
      return ordered.length ? ordered : DEFAULT_WIDGETS;
    });
  }

  return (
    <div className="space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-text">Dashboard</h2>
          <p className="text-xs text-text-muted">
            Sales overview board — pin widgets for your workspace.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={refreshing}
            onClick={() => void load()}
            className="rounded-full border border-line px-3 py-1.5 text-xs text-text disabled:opacity-50"
          >
            Refresh
          </button>
          <Link
            href="/app/agent-hub"
            className="rounded-full border border-line px-3 py-1.5 text-xs text-text"
          >
            Open Agent Hub
          </Link>
          <Link
            href="/app/sales/insights"
            className="rounded-full border border-line px-3 py-1.5 text-xs text-text"
          >
            Open Insights
          </Link>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="rounded-full bg-primary px-3 py-1.5 text-xs font-bold text-white"
          >
            Add dashboard
          </button>
        </div>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="rounded-[10px] border border-line bg-white p-4">
        <h3 className="mb-4 text-sm font-semibold text-text">Sales overview</h3>

        {enabled.has("insights") ? (
          <section className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {(
              [
                ["Calls made", insights?.calls_made ?? 0],
                ["Emails sent", insights?.emails_sent ?? 0],
                ["Meetings", insights?.meetings ?? 0],
                ["Tasks done", insights?.tasks_completed ?? 0],
                ["Activities", insights?.activities_total ?? 0],
              ] as const
            ).map(([label, value]) => (
              <div
                key={label}
                className="rounded-[8px] border border-line px-3 py-3"
              >
                <p className="text-[11px] uppercase tracking-wide text-text-soft">
                  {label}
                </p>
                <p className="mt-1 text-xl font-semibold text-text">{value}</p>
              </div>
            ))}
          </section>
        ) : null}

        <div className="grid gap-4 lg:grid-cols-2">
          {enabled.has("open_deals") ? (
            <section className="rounded-[10px] border border-line p-3">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-sm font-semibold text-text">Open deals</h4>
                <Link
                  href="/app/sales/deals/views/open/board"
                  className="text-xs text-info"
                >
                  View all
                </Link>
              </div>
              <ul className="divide-y divide-line text-sm">
                {deals.map((d) => (
                  <li key={d.id} className="flex justify-between py-2">
                    <Link
                      href={`/app/sales/deals/views/open/list`}
                      className="font-medium text-info"
                    >
                      {d.name || "Deal"}
                    </Link>
                    <span className="text-xs text-text-soft">
                      {d.amount != null ? `$${d.amount}` : "—"}
                    </span>
                  </li>
                ))}
                {!deals.length ? (
                  <li className="py-4 text-center text-text-soft">
                    No open deals
                  </li>
                ) : null}
              </ul>
            </section>
          ) : null}

          {enabled.has("due_tasks") ? (
            <section className="rounded-[10px] border border-line p-3">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-sm font-semibold text-text">Due today</h4>
                <Link
                  href="/app/sales/queue?due=today"
                  className="text-xs text-info"
                >
                  Start queue
                </Link>
              </div>
              <ul className="divide-y divide-line text-sm">
                {tasks.map((t) => (
                  <li key={t.id} className="flex justify-between py-2">
                    <Link
                      href="/app/sales/tasks/views/due_today/list"
                      className="font-medium text-text"
                    >
                      {t.title}
                    </Link>
                    <span className="text-xs text-text-soft">
                      {t.task_type || "task"}
                    </span>
                  </li>
                ))}
                {!tasks.length ? (
                  <li className="py-4 text-center text-text-soft">
                    Nothing due today
                  </li>
                ) : null}
              </ul>
            </section>
          ) : null}

          {enabled.has("target_accounts") ? (
            <section className="rounded-[10px] border border-line p-3 lg:col-span-2">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-sm font-semibold text-text">
                  Target accounts ({targetTotal})
                </h4>
                <Link
                  href="/app/sales/target-accounts"
                  className="text-xs text-info"
                >
                  View all
                </Link>
              </div>
              <ul className="grid gap-2 sm:grid-cols-2">
                {targets.slice(0, 8).map((a) => (
                  <li
                    key={a.id}
                    className="rounded-[8px] border border-line px-3 py-2 text-sm"
                  >
                    <p className="font-medium text-text">{a.name}</p>
                    <p className="text-xs text-text-soft">
                      {a.domain || "—"}
                      {a.open_deals != null ? ` · ${a.open_deals} deals` : ""}
                    </p>
                  </li>
                ))}
                {!targets.length ? (
                  <li className="text-sm text-text-soft">No target accounts</li>
                ) : null}
              </ul>
            </section>
          ) : null}
        </div>
      </div>

      {modalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-sm rounded-[12px] border border-line bg-white p-5 shadow-lg">
            <h3 className="text-sm font-semibold text-text">Dashboard widgets</h3>
            <p className="mt-1 text-xs text-text-muted">
              Choose widgets for your Sales overview board.
            </p>
            <ul className="mt-4 space-y-2">
              {ALL_WIDGETS.map((w) => (
                <li key={w.id}>
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={enabled.has(w.id)}
                      onChange={() => toggleWidget(w.id)}
                    />
                    {w.label}
                  </label>
                </li>
              ))}
            </ul>
            <div className="mt-4 flex justify-end">
              <button
                type="button"
                className="rounded-full bg-primary px-4 py-2 text-sm font-bold text-white"
                onClick={() => setModalOpen(false)}
              >
                Done
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}