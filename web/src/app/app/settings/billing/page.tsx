"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getSubscription,
  getUsageSummary,
  putSubscription,
  type SubscriptionItem,
  type UsageSummary,
} from "@/lib/api/billing";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function BillingSettingsPage() {
  const { ready, tenantId } = useAuth();
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [sub, setSub] = useState<SubscriptionItem | null>(null);
  const [plan, setPlan] = useState("free");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [u, s] = await Promise.all([getUsageSummary(30), getSubscription()]);
      setUsage(u);
      setSub(s);
      setPlan(s.plan_code);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load billing"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onSavePlan() {
    setBusy(true);
    setNotice(null);
    try {
      const updated = await putSubscription({ plan_code: plan, status: "active" });
      setSub(updated);
      setNotice("Plan updated (stub — no payment)");
    } catch (err) {
      setError(errMessage(err, "Plan update failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Billing & usage"
        description="Usage metering and subscription plan stub (M19)."
      />
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </p>
      ) : null}

      <section className="card space-y-3 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-bold">Subscription</h2>
          {sub ? <StatusPill tone="success">{sub.status}</StatusPill> : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
            value={plan}
            onChange={(e) => setPlan(e.target.value)}
          >
            <option value="free">free</option>
            <option value="starter">starter</option>
            <option value="growth">growth</option>
            <option value="enterprise">enterprise</option>
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onSavePlan()}
            className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
          >
            Save plan
          </button>
        </div>
      </section>

      <section className="card p-5">
        <h2 className="mb-3 text-sm font-bold">
          Usage (last {usage?.days ?? 30} days)
        </h2>
        {!usage || Object.keys(usage.by_type).length === 0 ? (
          <p className="text-sm text-text-muted">No usage events yet.</p>
        ) : (
          <ul className="space-y-2">
            {Object.entries(usage.by_type).map(([type, row]) => (
              <li
                key={type}
                className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-sm"
              >
                <span>{type}</span>
                <span className="font-bold">
                  {row.quantity} ({row.events} events)
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
