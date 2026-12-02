"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  Inbox,
  Sparkles,
  X,
} from "lucide-react";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { ApiError } from "@/lib/api/client";
import {
  activateMarketplaceAgent,
  deactivateMarketplaceAgent,
  getAgentHubMarketplace,
  type AgentHubMarketplaceAgent,
} from "@/lib/api/agentHub";
import { landingFor } from "@/lib/agent-hub/marketplaceLandings";
import { useAuth } from "@/lib/auth/AuthProvider";
import { listCampaigns, type CampaignItem } from "@/lib/api/platform";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketplaceAgentLandingPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const landing = useMemo(() => landingFor(id), [id]);
  const [mp, setMp] = useState<AgentHubMarketplaceAgent | null>(null);
  const [campaigns, setCampaigns] = useState<CampaignItem[]>([]);
  const [selectedEmail, setSelectedEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await getAgentHubMarketplace();
      const item = (body.items || []).find((a) => a.id === id) || null;
      setMp(item);
      setError(null);
      if (id === "nurture") {
        const camps = await listCampaigns().catch(() => ({ items: [] as CampaignItem[] }));
        setCampaigns(camps.items || []);
      }
    } catch (err) {
      setError(errMessage(err, "Failed to load agent"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function toggleActive(next: boolean) {
    setBusy(true);
    setNotice(null);
    try {
      if (next) {
        const res = await activateMarketplaceAgent(id);
        setNotice(`${res.agent.name} is active`);
        if (res.agent.id) {
          // stay on landing; refresh status
        }
      } else {
        await deactivateMarketplaceAgent(id);
        setNotice("Agent deactivated");
      }
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not update agent"));
    } finally {
      setBusy(false);
    }
  }

  if (!landing) {
    return (
      <HubShell title="Agent Hub" tabs={AGENT_HUB_TABS}>
        <div className="p-6">
          <p className="text-sm text-text-muted">Unknown marketplace agent.</p>
          <Link href="/app/agent-hub" className="mt-3 inline-block text-sm text-info">
            Back to overview
          </Link>
        </div>
      </HubShell>
    );
  }

  const active = Boolean(mp?.enabled);

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/agent-hub/inbox"
            className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-line-strong bg-white px-3.5 text-sm"
          >
            <Inbox className="h-4 w-4 text-text-muted" />
            Agent Inbox
          </Link>
          <AgentHubCreateMenu />
        </>
      }
    >
      <div className="mx-auto max-w-5xl space-y-4 p-5 md:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <button
              type="button"
              onClick={() => router.push("/app/agent-hub")}
              className="text-xs font-medium text-info hover:underline"
            >
              ← Overview
            </button>
            <h1 className="mt-2 flex items-center gap-2 text-xl font-semibold text-text">
              {landing.name}
              {landing.beta ? (
                <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-violet-700">
                  Beta
                </span>
              ) : null}
            </h1>
          </div>
          <button
            type="button"
            onClick={() => router.push("/app/agent-hub")}
            className="rounded-[6px] p-1.5 text-text-muted hover:bg-bg-muted"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error ? (
          <p className="rounded-[8px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p className="rounded-[8px] border border-line bg-bg-muted px-3 py-2 text-sm text-text">
            {notice}
          </p>
        ) : null}

        {landing.introStyle === "nurture" ? (
          <div className="overflow-hidden rounded-[12px] border border-line bg-gradient-to-br from-orange-50 via-white to-sky-50 p-6 md:p-8">
            <p className="text-sm font-semibold text-text-muted">Meet {landing.name}</p>
            <h2 className="mt-1 font-serif text-2xl font-semibold tracking-tight text-text md:text-3xl">
              {landing.headline}
            </h2>

            <label className="mt-8 block space-y-2">
              <span className="text-sm font-medium text-text">
                Choose an automated email to personalize
              </span>
              <select
                className="h-11 w-full rounded-[8px] border border-line bg-white px-3 text-sm"
                value={selectedEmail}
                onChange={(e) => setSelectedEmail(e.target.value)}
              >
                <option value="">Select email</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
                <option value="__manual">Manual nurture sequence</option>
              </select>
            </label>

            <ul className="relative mt-8 space-y-6 border-l border-line pl-6">
              {(landing.nurtureSteps || []).map((step) => (
                <li key={step.title} className="relative">
                  <span className="absolute -left-[31px] top-1 h-3 w-3 rounded-full border-2 border-white bg-orange" />
                  <p className="text-sm font-semibold text-text">{step.title}</p>
                  <p className="mt-1 text-sm text-text-muted">{step.body}</p>
                </li>
              ))}
            </ul>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={busy || !selectedEmail}
                onClick={async () => {
                  if (!active) await toggleActive(true);
                  router.push(landing.continueHref);
                }}
                className="inline-flex h-10 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Get started
              </button>
              <Link
                href="/app/agent-hub/context"
                className="text-sm text-info hover:underline"
              >
                How nurture uses your CRM context
              </Link>
            </div>
          </div>
        ) : (
          <div className="grid gap-5 rounded-[12px] border border-line bg-white p-5 lg:grid-cols-[1.15fr_0.85fr] lg:p-7">
            <div>
              <h2 className="text-xl font-semibold leading-snug text-text md:text-2xl">
                {landing.headline}
              </h2>
              <ul className="mt-4 space-y-2">
                {landing.bullets.map((b) => (
                  <li key={b} className="flex gap-2 text-sm text-text-muted">
                    <ArrowRight className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                    <span>{b}</span>
                  </li>
                ))}
                {landing.creditNote ? (
                  <li className="flex gap-2 text-sm text-text-soft">
                    <Sparkles className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{landing.creditNote}</span>
                  </li>
                ) : null}
              </ul>

              <div className="mt-6 rounded-[10px] border border-line p-4">
                <div className="flex items-start gap-2">
                  {active ? (
                    <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" />
                  ) : (
                    <span className="mt-1 h-5 w-5 rounded-full border-2 border-line-strong" />
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-text">
                      {active
                        ? `${landing.name} is active`
                        : `${landing.name} is inactive`}
                    </p>
                    <p className="mt-1 text-sm text-text-muted">
                      {active
                        ? `Ready to plan and assist. Metric signal: ${mp?.metric_label || "Ready"}.`
                        : "Activate to enable suggestions, drafts, and workflow hooks for this agent."}
                    </p>

                    <ul className="mt-4 divide-y divide-line rounded-[8px] border border-line">
                      {landing.settings.map((s) => (
                        <li
                          key={s.label}
                          className="flex items-center justify-between gap-3 px-3 py-2.5"
                        >
                          <div>
                            <p className="text-sm font-medium text-text">{s.label}</p>
                            <p className="text-xs text-text-muted">{s.blurb}</p>
                          </div>
                          <Link
                            href={s.href}
                            className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-info hover:underline"
                          >
                            Open settings
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </li>
                      ))}
                    </ul>
                    <p className="mt-2 text-[11px] text-text-soft">
                      Some settings may require admin access.
                    </p>
                  </div>
                </div>

                <div className="mt-5 flex flex-wrap items-center gap-3">
                  {!active ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void toggleActive(true)}
                      className="inline-flex h-10 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
                    >
                      Activate agent
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => router.push(landing.continueHref)}
                      className="inline-flex h-10 items-center gap-1.5 rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
                    >
                      <Sparkles className="h-4 w-4" />
                      {landing.continueLabel}
                    </button>
                  )}
                  {active ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void toggleActive(false)}
                      className="h-10 rounded-[6px] border border-line px-3 text-sm font-medium disabled:opacity-50"
                    >
                      Deactivate
                    </button>
                  ) : null}
                  <Link
                    href={landing.workspaceHref}
                    className="inline-flex items-center gap-1 text-sm text-info hover:underline"
                  >
                    {landing.workspaceLabel}
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                  {mp?.agent_id ? (
                    <Link
                      href={`/app/agent-hub/agents/${mp.agent_id}`}
                      className="text-sm text-info hover:underline"
                    >
                      Agent configuration
                    </Link>
                  ) : null}
                </div>
              </div>
            </div>

            <div className="rounded-[10px] border border-line bg-bg-muted/40 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-text-soft">
                {landing.previewTitle}
              </p>
              <dl className="mt-3 space-y-3">
                {landing.previewRows.map((row) => (
                  <div key={row.label}>
                    <dt className="text-[11px] font-semibold uppercase tracking-wide text-text-soft">
                      {row.label}
                    </dt>
                    <dd className="text-sm text-text">{row.value}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-6 rounded-[8px] border border-dashed border-line bg-white p-3">
                <p className="text-xs font-medium text-text-muted">
                  Generating next steps…
                </p>
                <button
                  type="button"
                  className="mt-3 h-8 rounded-[6px] bg-[#ff7a59] px-3 text-xs font-bold text-white"
                  onClick={() => {
                    if (active) router.push(landing.continueHref);
                    else void toggleActive(true).then(() => router.push(landing.continueHref));
                  }}
                >
                  Approve
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </HubShell>
  );
}
