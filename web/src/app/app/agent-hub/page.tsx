"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  GitBranch,
  Heart,
  Inbox,
  Megaphone,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { ApiError } from "@/lib/api/client";
import {
  getAgentHubAnalytics,
  getAgentHubOverview,
  type AgentHubOverview,
  type AgentHubOutcome,
} from "@/lib/api/agentHub";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function OutcomeIcon({ name }: { name: string }) {
  const cls = "h-6 w-6 text-orange";
  if (name === "megaphone") return <Megaphone className={cls} />;
  if (name === "target") return <Target className={cls} />;
  if (name === "heart") return <Heart className={cls} />;
  return <TrendingUp className={cls} />;
}

function OutcomeCard({ outcome }: { outcome: AgentHubOutcome }) {
  return (
    <div className="flex min-h-[280px] flex-col rounded-[10px] border border-line bg-white p-4">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-[8px] bg-orange-soft/60">
        <OutcomeIcon name={outcome.icon} />
      </div>
      <h3 className="text-[15px] font-semibold text-text">{outcome.title}</h3>
      <p className="mt-0.5 text-xs text-text-muted">{outcome.goal}</p>

      <p className="mb-2 mt-5 text-[11px] font-semibold uppercase tracking-wide text-text-soft">
        Manage featured agents
      </p>
      <ul className="space-y-1.5">
        {outcome.agents.map((agent) => {
          const landingHref = `/app/agent-hub/marketplace/${agent.id}`;
          const enabled = agent.enabled || agent.active;
          return (
            <li key={agent.id}>
              <div className="flex items-center justify-between gap-2 rounded-[8px] border border-transparent px-2.5 py-2 hover:border-line hover:bg-bg-muted">
                <Link
                  href={landingHref}
                  title={`Open ${agent.name} landing`}
                  className="flex min-w-0 flex-1 items-center gap-2"
                >
                  {enabled ? (
                    <span
                      className="h-2 w-2 shrink-0 rounded-full bg-emerald-500"
                      title="Connected"
                    />
                  ) : (
                    <span className="h-2 w-2 shrink-0 rounded-full bg-line-strong" />
                  )}
                  <span className="truncate text-sm font-medium text-text">
                    {agent.name}
                  </span>
                  {enabled ? (
                    <span className="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                      Connected
                    </span>
                  ) : null}
                </Link>
                <span className="flex shrink-0 items-center gap-1.5">
                  <span className="text-xs tabular-nums text-text-muted">
                    {agent.metric_label}
                  </span>
                  <Link
                    href={landingHref}
                    className={`inline-flex h-7 items-center rounded-[6px] px-2.5 text-[11px] font-bold ${
                      enabled
                        ? "border border-line text-text"
                        : "bg-primary text-white"
                    }`}
                  >
                    {enabled ? "Manage" : "Activate"}
                  </Link>
                </span>
              </div>
            </li>
          );
        })}
        {!outcome.agents.length ? (
          <li className="px-2 text-xs text-text-soft">No agents in this outcome yet.</li>
        ) : null}
      </ul>
    </div>
  );
}

export default function AgentHubPage() {
  const { ready, tenantId } = useAuth();
  const [data, setData] = useState<AgentHubOverview | null>(null);
  const [analytics, setAnalytics] = useState<Awaited<
    ReturnType<typeof getAgentHubAnalytics>
  > | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [res, a] = await Promise.all([
        getAgentHubOverview(),
        getAgentHubAnalytics().catch(() => null),
      ]);
      const aeo = (res.marketplace ?? []).find((m) =>
        /aeo/i.test(`${m.id} ${m.name} ${m.category}`),
      );
      if (aeo) {
        const outcomes = res.outcomes.map((o) => {
          if (o.id !== "build_demand" && o.id !== "build-demand") return o;
          const has = o.agents.some((x) => x.id === aeo.id);
          if (has) return o;
          return { ...o, agents: [aeo, ...o.agents] };
        });
        res.outcomes = outcomes;
      }
      setData(res);
      setAnalytics(a);
      setError(null);
    } catch (err) {
      setData(null);
      setAnalytics(null);
      setError(errMessage(err, "Could not load Agent Hub"));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/agent-hub/inbox"
            className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-line-strong bg-white px-3.5 text-sm text-text hover:bg-bg-muted"
          >
            <Inbox className="h-4 w-4 text-text-muted" />
            Agent Inbox
          </Link>
          <AgentHubCreateMenu />
        </>
      }
    >
      <div className="space-y-8 p-5 md:p-6">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        {analytics ? (
          <section className="rounded-[10px] border border-line bg-white p-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {(
                [
                  ["Agents", analytics.active_agents, `${analytics.total_agents} total`],
                  ["Success rate", `${analytics.success_rate_pct}%`, `${analytics.successful_executions} ok`],
                  ["Executions", analytics.total_executions, `${analytics.failed_executions} failed`],
                  ["Inbox", analytics.inbox_pending, "pending"],
                  ["Est. cost", `$${analytics.estimated_cost_usd.toFixed(2)}`, `${analytics.tokens_consumed} tokens`],
                ] as const
              ).map(([label, value, sub]) => (
                <div key={label} className="rounded-[8px] border border-line bg-bg-muted/30 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-text-soft">
                    {label}
                  </p>
                  <p className="text-lg font-semibold tabular-nums text-text">{value}</p>
                  <p className="text-xs text-text-muted">{sub}</p>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        <section>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-text">
                <Sparkles className="h-4 w-4 text-primary" />
                Run your AI team by outcome
              </h2>
              <p className="mt-1 text-sm text-text-muted">
                {busy && !data
                  ? "Loading live CRM signals…"
                  : `${data?.metrics.studio_agents ?? 0} studio agents · ${data?.metrics.workflows_active ?? 0} active workflows · ${data?.attention_count ?? 0} needing attention`}
              </p>
            </div>
            <Link
              href="/app/agent-hub/agents"
              className="text-xs font-medium text-info hover:underline"
            >
              Browse all agents
            </Link>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {(data?.outcomes ?? []).map((outcome) => (
              <OutcomeCard key={outcome.id} outcome={outcome} />
            ))}
            {!data && busy
              ? Array.from({ length: 4 }).map((_, i) => (
                  <div
                    key={i}
                    className="min-h-[280px] animate-pulse rounded-[10px] border border-line bg-bg-muted/50"
                  />
                ))
              : null}
          </div>
        </section>

        <section>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-text">
                Use an automation built from your account data
              </h2>
              <p className="mt-1 text-sm text-text-muted">
                Suggested workflows from ownership gaps, deal hygiene, and engagement.
              </p>
            </div>
            <Link
              href="/app/automation"
              className="text-xs font-medium text-info hover:underline"
            >
              Automation Overview
            </Link>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            {(data?.suggestions ?? []).map((s) => (
              <Link
                key={s.id}
                href={
                  s.template_id
                    ? `/app/agent-hub/workflows?template=${encodeURIComponent(s.template_id)}&auto=1`
                    : s.href
                }
                className="group rounded-[10px] border border-line bg-white p-4 transition hover:border-slate-300 hover:shadow-sm"
              >
                <div className="mb-3 flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-bg-muted">
                    <GitBranch className="h-4 w-4 text-text-muted" />
                  </div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-text-soft">
                    Workflow
                  </p>
                </div>
                <p className="text-sm font-semibold text-text group-hover:text-primary">
                  {s.title}
                </p>
                <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-text-muted">
                  {s.description}
                </p>
                <p className="mt-3 text-xs font-semibold text-info">
                  Open in workflow editor →
                </p>
              </Link>
            ))}
            {!data?.suggestions?.length && !busy ? (
              <p className="text-sm text-text-soft md:col-span-3">
                No suggestions yet — your CRM ownership and deal amounts look healthy.
              </p>
            ) : null}
          </div>
        </section>
      </div>
    </HubShell>
  );
}
