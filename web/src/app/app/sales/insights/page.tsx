"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ApiError } from "@/lib/api/client";
import {
  getSalesInsights,
  getSalesSummary,
  type SalesInsights,
  type SalesSummary,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

type Period = "week" | "month";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function AttainmentBar({
  label,
  value,
  target,
  href,
}: {
  label: string;
  value: number;
  target: number;
  href?: string;
}) {
  const pct = target > 0 ? Math.min(100, Math.round((value / target) * 100)) : 0;
  const inner = (
    <div className="rounded-[8px] border border-line px-3 py-3">
      <p className="text-[11px] uppercase tracking-wide text-text-soft">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-text">{value}</p>
      {target > 0 ? (
        <div className="mt-2">
          <div className="h-1.5 overflow-hidden rounded-full bg-bg-muted">
            <div
              className="h-full rounded-full bg-primary"
              style={{ width: `${pct}%` }}
            />
          </div>
          <p className="mt-1 text-[11px] text-text-soft">
            {pct}% of {target} goal
          </p>
        </div>
      ) : null}
    </div>
  );
  if (href) {
    return (
      <Link href={href} className="block hover:opacity-90">
        {inner}
      </Link>
    );
  }
  return inner;
}

export default function SalesInsightsPage() {
  const { ready, tenantId } = useAuth();
  const [period, setPeriod] = useState<Period>("week");
  const [insights, setInsights] = useState<SalesInsights | null>(null);
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [i, s] = await Promise.all([
        getSalesInsights().catch(() => null),
        getSalesSummary(),
      ]);
      setInsights(i);
      setSummary(s);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Could not load insights"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const periodLabel = period === "week" ? "This week" : "This month";
  const callsConnected = insights?.calls_made ?? 0;

  const metrics: {
    label: string;
    value: number;
    target?: number;
    href?: string;
  }[] = [
    {
      label: "Calls made",
      value: insights?.calls_made ?? 0,
      target: 50,
      href: "/app/sales/activity?view=calls",
    },
    {
      label: "Calls connected",
      value: callsConnected,
      target: 30,
      href: "/app/sales/activity?view=calls",
    },
    {
      label: "Emails sent",
      value: insights?.emails_sent ?? 0,
      target: 40,
      href: "/app/sales/activity?view=emails",
    },
    {
      label: "Meetings delivered",
      value: insights?.meetings ?? summary?.meetings_today ?? 0,
      target: 10,
      href: "/app/sales/schedule",
    },
    {
      label: "Tasks completed",
      value: insights?.tasks_completed ?? 0,
      target: 25,
      href: "/app/sales/tasks/views/all/list",
    },
    {
      label: "Pipeline (open deals)",
      value: summary?.deals_open ?? 0,
      href: "/app/sales/deals/views/open/board",
    },
    {
      label: "Activities total",
      value: insights?.activities_total ?? summary?.activities_today ?? 0,
      href: "/app/sales/activity",
    },
    {
      label: "Stalled deals",
      value: summary?.stalled_deals_count ?? 0,
      href: "/app/sales/deals/views/open/board",
    },
  ];

  return (
    <div className="space-y-5 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-text">Insights</h2>
          <p className="text-xs text-text-muted">
            Activity report — {periodLabel} (HubSpot Sales Insights parity).
          </p>
        </div>
        <div className="flex gap-1 rounded-full border border-line p-0.5">
          {(
            [
              ["week", "This week"],
              ["month", "This month"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setPeriod(id)}
              className={`rounded-full px-3 py-1.5 text-xs ${
                period === id
                  ? "bg-bg-muted font-semibold text-text"
                  : "text-text-muted"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <section className="rounded-[10px] border border-line bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-text">
          Your activities — {periodLabel}
        </h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {metrics.map((m) => (
            <AttainmentBar
              key={m.label}
              label={m.label}
              value={m.value}
              target={m.target ?? 0}
              href={m.href}
            />
          ))}
        </div>
      </section>

      <section className="rounded-[10px] border border-line bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-text">Pipeline snapshot</h3>
        <ul className="space-y-2 text-sm text-text-muted">
          <li className="flex justify-between">
            <Link href="/app/sales/deals/views/open/list" className="text-info">
              Open deals
            </Link>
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
            <Link href="/app/sales/activity" className="text-info">
              Activities today
            </Link>
            <span className="font-semibold text-text">
              {summary?.activities_today ?? 0}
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
        </ul>
        <Link
          href="/app/sales/dashboard"
          className="mt-3 inline-flex text-xs font-medium text-info"
        >
          Open Dashboard
        </Link>
      </section>
    </div>
  );
}