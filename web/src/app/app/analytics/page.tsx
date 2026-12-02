"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  Clock3,
  MessageSquare,
  PhoneCall,
  PhoneOutgoing,
  UserRound,
  Megaphone,
  ArrowLeftRight,
  Building2,
  UserPlus,
  Handshake,
  Inbox,
  Ticket,
  GitBranch,
} from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { KpiCard } from "@/components/KpiCard";
import { ApiError } from "@/lib/api/client";
import {
  getAnalyticsSummary,
  type AnalyticsSummary,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function AnalyticsPage() {
  const { ready, tenantId } = useAuth();
  const [data, setData] = useState<AnalyticsSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await getAnalyticsSummary(30);
      setData(body);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load analytics"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const calls = data?.calls;
  const m = data?.modules;

  return (
    <div>
      <PageHeader
        title="Analytics"
        description="Cross-module counts, call volume, and channel activity (last 30 days)."
      />
      {error ? (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total calls"
          value={String(calls?.total ?? "—")}
          icon={PhoneCall}
          tone="blue"
        />
        <KpiCard
          label="Success rate"
          value={calls ? `${calls.success_rate}%` : "—"}
          icon={BarChart3}
          tone="green"
        />
        <KpiCard
          label="Minutes"
          value={String(calls?.minutes ?? "—")}
          icon={Clock3}
          tone="violet"
        />
        <KpiCard
          label="WhatsApp msgs"
          value={String(data?.whatsapp_messages ?? "—")}
          icon={MessageSquare}
          tone="orange"
        />
      </div>

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Outbound"
          value={String(calls?.outbound ?? "—")}
          icon={PhoneOutgoing}
          tone="blue"
          delay={0.05}
        />
        <KpiCard
          label="Transfers"
          value={String(calls?.transferred ?? "—")}
          icon={ArrowLeftRight}
          tone="violet"
          delay={0.08}
        />
        <KpiCard
          label="Contacts"
          value={String(data?.contacts ?? "—")}
          icon={UserRound}
          tone="green"
          delay={0.11}
        />
        <KpiCard
          label="Campaigns"
          value={String(data?.campaigns ?? "—")}
          icon={Megaphone}
          tone="orange"
          delay={0.14}
        />
      </div>

      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-text-soft">
        Workspace modules
      </h2>
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Companies"
          value={String(m?.companies ?? "—")}
          icon={Building2}
          tone="blue"
        />
        <KpiCard
          label="Leads"
          value={String(m?.leads ?? "—")}
          icon={UserPlus}
          tone="green"
          delay={0.03}
        />
        <KpiCard
          label="Deals (open / total)"
          value={m ? `${m.deals_open} / ${m.deals}` : "—"}
          icon={Handshake}
          tone="violet"
          delay={0.06}
        />
        <KpiCard
          label="Open conversations"
          value={String(m?.conversations_open ?? "—")}
          icon={Inbox}
          tone="orange"
          delay={0.09}
        />
        <KpiCard
          label="Open tickets"
          value={String(m?.tickets_open ?? "—")}
          icon={Ticket}
          tone="blue"
          delay={0.12}
        />
        <KpiCard
          label="Workflows (active / total)"
          value={m ? `${m.workflows_active} / ${m.workflows}` : "—"}
          icon={GitBranch}
          tone="green"
          delay={0.15}
        />
        <KpiCard
          label="Voice calls"
          value={String(m?.voice_calls ?? "—")}
          icon={PhoneCall}
          tone="violet"
          delay={0.18}
        />
        <KpiCard
          label="WhatsApp msgs"
          value={String(m?.whatsapp_messages ?? "—")}
          icon={MessageSquare}
          tone="orange"
          delay={0.21}
        />
      </div>

      <div className="card p-5">
        <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide text-text-soft">
          Daily call volume
        </h2>
        <div className="flex h-40 items-end gap-1">
          {(data?.daily_calls ?? []).map((d) => {
            const max = Math.max(
              1,
              ...(data?.daily_calls.map((x) => x.count) ?? [1]),
            );
            const h = Math.round((d.count / max) * 100);
            return (
              <div
                key={d.day ?? `${d.count}`}
                className="flex flex-1 flex-col items-center justify-end gap-1"
                title={`${d.day}: ${d.count}`}
              >
                <div
                  className="w-full rounded-t bg-primary/80"
                  style={{ height: `${Math.max(h, 4)}%` }}
                />
              </div>
            );
          })}
          {!data?.daily_calls?.length ? (
            <p className="text-sm text-text-soft">No call data in this period.</p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
