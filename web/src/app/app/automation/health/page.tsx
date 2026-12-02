"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AutomationShell } from "@/components/automation/AutomationShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getAutomationHealth,
  type AutomationHealth,
} from "@/lib/api/automation";
import { updateWorkflow } from "@/lib/api/workflows";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function AutomationHealthPage() {
  const { ready, tenantId } = useAuth();
  const [data, setData] = useState<AutomationHealth | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await getAutomationHealth();
      setData(body);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load health"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function turnOff(id: string) {
    setBusyId(id);
    try {
      await updateWorkflow(id, { status: "paused" });
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not turn off workflow"));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AutomationShell subtitle="Review workflows with issues and unused workflows.">
      <div className="space-y-5 p-5">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <section className="grid gap-3 sm:grid-cols-2">
          {(data?.reports || []).map((r) => (
            <div key={r.id} className="rounded-[12px] border border-line bg-white px-4 py-3">
              <p className="text-xs text-text-soft">{r.label}</p>
              <p className="text-3xl font-semibold">{r.count}</p>
            </div>
          ))}
        </section>

        <section className="rounded-[12px] border border-line bg-white">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold">Workflows needing review</h2>
            <Link
              href="/app/workflows?view=needs_review"
              className="text-xs font-medium text-info"
            >
              Needs review
            </Link>
          </div>
          <ul className="divide-y divide-line">
            {(data?.needs_review || []).map((item) => (
              <li
                key={item.workflow_id}
                className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="truncate text-sm font-medium">{item.name}</p>
                    <StatusPill
                      tone={item.severity === "high" ? "warn" : "muted"}
                    >
                      {item.severity}
                    </StatusPill>
                  </div>
                  <p className="text-xs text-text-muted">
                    {item.error_count} error(s) · {item.last_error}
                  </p>
                </div>
                <Link
                  href={item.href}
                  className="inline-flex h-8 items-center justify-center rounded-full border border-line px-3 text-xs font-semibold"
                >
                  Fix
                </Link>
              </li>
            ))}
            {!data?.needs_review?.length ? (
              <li className="px-4 py-10 text-center text-sm text-text-soft">
                No workflows need review — no failed runs in the last 7 days.
              </li>
            ) : null}
          </ul>
        </section>

        <section className="rounded-[12px] border border-line bg-white">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold">Unused workflows</h2>
            <Link
              href="/app/workflows?view=unused"
              className="text-xs font-medium text-info"
            >
              Unused
            </Link>
          </div>
          <ul className="divide-y divide-line">
            {(data?.unused || []).map((item) => (
              <li
                key={item.workflow_id}
                className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{item.name}</p>
                  <p className="text-xs text-text-muted">{item.reason}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link
                    href={item.href}
                    className="inline-flex h-8 items-center rounded-full border border-line px-3 text-xs font-semibold"
                  >
                    Details
                  </Link>
                  {item.status === "active" ? (
                    <button
                      type="button"
                      disabled={busyId === item.workflow_id}
                      onClick={() => void turnOff(item.workflow_id)}
                      className="inline-flex h-8 items-center rounded-full border border-line px-3 text-xs font-semibold disabled:opacity-50"
                    >
                      Turn off
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
            {!data?.unused?.length ? (
              <li className="px-4 py-10 text-center text-sm text-text-soft">
                No unused workflows.
              </li>
            ) : null}
          </ul>
        </section>
      </div>
    </AutomationShell>
  );
}
