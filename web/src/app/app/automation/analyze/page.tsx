"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AutomationShell } from "@/components/automation/AutomationShell";
import { ApiError } from "@/lib/api/client";
import {
  getAutomationAnalyze,
  type AutomationAnalyze,
} from "@/lib/api/automation";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function AutomationAnalyzePage() {
  const { ready, tenantId } = useAuth();
  const [data, setData] = useState<AutomationAnalyze | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [compare, setCompare] = useState("Compare groups of workflows");
  const [group, setGroup] = useState("All workflows");
  const [range, setRange] = useState("Last 30 days");

  const load = useCallback(async () => {
    try {
      const body = await getAutomationAnalyze();
      setData(body);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load analyze"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const max = Math.max(
    1,
    ...(data?.enrollments_by_month || []).map((m) => m.count),
  );

  return (
    <AutomationShell subtitle="Review enrollment performance and opportunities to automate more processes.">
      <div className="space-y-5 p-5">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <div className="flex flex-wrap items-end gap-3 rounded-[10px] border border-line bg-white p-3">
          <label className="text-xs text-text-soft">
            Compare
            <select
              value={compare}
              onChange={(e) => setCompare(e.target.value)}
              className="mt-1 block h-9 min-w-[200px] rounded-[6px] border border-line px-2 text-sm"
            >
              {(data?.filters.compare || []).map((o) => (
                <option key={o}>{o}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-text-soft">
            Groups
            <select
              value={group}
              onChange={(e) => setGroup(e.target.value)}
              className="mt-1 block h-9 min-w-[160px] rounded-[6px] border border-line px-2 text-sm"
            >
              {(data?.filters.groups || []).map((o) => (
                <option key={o}>{o}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-text-soft">
            For the date range
            <select
              value={range}
              onChange={(e) => setRange(e.target.value)}
              className="mt-1 block h-9 min-w-[160px] rounded-[6px] border border-line px-2 text-sm"
            >
              {(data?.filters.date_range || []).map((o) => (
                <option key={o}>{o}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => {
              setCompare("Compare groups of workflows");
              setGroup("All workflows");
              setRange("Last 30 days");
            }}
            className="h-9 rounded-full border border-line px-3 text-xs font-medium"
          >
            Clear filters
          </button>
        </div>

        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Total enrollments", data?.summary.total_enrollments ?? 0],
            ["Last 30 days", data?.summary.enrollments_last_30_days ?? 0],
            ["Completed", data?.summary.completed ?? 0],
            ["Failed", data?.summary.failed ?? 0],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-[10px] border border-line px-4 py-3">
              <p className="text-xs text-text-soft">{label}</p>
              <p className="text-2xl font-semibold">{value}</p>
            </div>
          ))}
        </section>

        <section className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-[12px] border border-line bg-white p-4">
            <h2 className="mb-3 text-sm font-semibold">Enrollment over time</h2>
            <ul className="space-y-2">
              {(data?.enrollments_by_month || []).map((m) => (
                <li key={m.month} className="flex items-center gap-3">
                  <span className="w-20 text-xs text-text-muted">{m.month}</span>
                  <div className="h-2 flex-1 rounded-full bg-bg-muted">
                    <div
                      className="h-2 rounded-full bg-primary/80"
                      style={{
                        width: `${Math.max(4, (m.count / max) * 100)}%`,
                      }}
                    />
                  </div>
                  <span className="w-8 text-right text-xs font-medium">{m.count}</span>
                </li>
              ))}
              {!data?.enrollments_by_month?.some((m) => m.count > 0) ? (
                <li className="py-6 text-center text-sm text-text-soft">
                  No enrollments yet for this period.
                </li>
              ) : null}
            </ul>
          </div>

          <div className="rounded-[12px] border border-line bg-white p-4">
            <h2 className="mb-3 text-sm font-semibold">Top workflows by enrollments</h2>
            <ul className="divide-y divide-line">
              {(data?.top_workflows || []).map((w) => (
                <li key={w.workflow_id}>
                  <Link
                    href={w.href}
                    className="flex items-center justify-between gap-3 py-2.5 hover:bg-bg-muted"
                  >
                    <span className="truncate text-sm font-medium">{w.name}</span>
                    <span className="text-xs text-text-muted">{w.enrollments}</span>
                  </Link>
                </li>
              ))}
              {!data?.top_workflows?.length ? (
                <li className="py-6 text-center text-sm text-text-soft">
                  No enrollment data yet.
                </li>
              ) : null}
            </ul>
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-sm font-semibold">
            Opportunities to automate more processes
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {(data?.opportunities || []).map((o) => (
              <article
                key={o.id}
                className="rounded-[12px] border border-line bg-white p-4"
              >
                <h3 className="text-sm font-semibold">{o.title}</h3>
                <p className="mt-1 text-xs text-text-muted">{o.description}</p>
                <Link
                  href={o.href}
                  className="mt-3 inline-flex h-8 items-center rounded-full border border-line px-3 text-xs font-semibold"
                >
                  {o.cta}
                </Link>
              </article>
            ))}
            {!data?.opportunities?.length ? (
              <p className="col-span-full rounded-[12px] border border-dashed border-line px-4 py-8 text-center text-sm text-text-soft">
                No automation opportunities right now.
              </p>
            ) : null}
          </div>
        </section>
      </div>
    </AutomationShell>
  );
}
