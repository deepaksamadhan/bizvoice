"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  activateMarketplaceAgent,
  deactivateMarketplaceAgent,
  getAgentHubMarketplace,
  type AgentHubMarketplaceAgent,
} from "@/lib/api/agentHub";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const SECTION_ORDER = [
  { id: "attention", title: "Getting attention today", match: /aeo|visibility|content|campaign/i },
  { id: "new", title: "New arrivals", match: /new|recent/i },
  { id: "build_demand", title: "Build demand", match: /demand|nurture|prospect/i },
  { id: "win_deals", title: "Win deals", match: /deal|sales|pipeline/i },
  { id: "delight", title: "Delight customers", match: /customer|support|success/i },
  { id: "scale", title: "Scale growth", match: /scale|revenue|data/i },
  { id: "all", title: "Explore all", match: /.*/ },
] as const;

function AgentCard({
  agent,
  busy,
  onToggle,
}: {
  agent: AgentHubMarketplaceAgent;
  busy: boolean;
  onToggle: (a: AgentHubMarketplaceAgent) => void;
}) {
  const enabled = agent.enabled || agent.active;
  return (
    <div className="flex flex-col rounded-[10px] border border-line bg-white p-4">
      <div className="mb-2 flex items-start justify-between gap-2">
        <p className="text-sm font-semibold text-text">{agent.name}</p>
        <StatusPill tone={enabled ? "success" : "muted"}>
          {enabled ? "Active" : "Ready"}
        </StatusPill>
      </div>
      <p className="flex-1 text-xs text-text-muted">{agent.description}</p>
      <p className="mt-2 text-xs font-medium text-info">{agent.metric_label}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => onToggle(agent)}
          className="h-8 rounded-[6px] border border-line px-3 text-xs font-semibold disabled:opacity-50"
        >
          {enabled ? "Deactivate" : "Add"}
        </button>
        <Link
          href={agent.href || `/app/agent-hub/marketplace/${agent.id}`}
          className="inline-flex h-8 items-center rounded-[6px] bg-primary px-3 text-xs font-bold text-white"
        >
          {enabled ? "Open" : "Get started"}
        </Link>
      </div>
    </div>
  );
}

export default function AgentHubMarketplacePage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<AgentHubMarketplaceAgent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await getAgentHubMarketplace();
      setItems(res.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load marketplace"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const sections = useMemo(() => {
    const used = new Set<string>();
    const result: { title: string; agents: AgentHubMarketplaceAgent[] }[] = [];
    for (const sec of SECTION_ORDER) {
      const agents = items.filter((a) => {
        if (used.has(a.id) && sec.id !== "all") return false;
        const hay = `${a.name} ${a.category} ${a.description} ${a.id}`.toLowerCase();
        const hit = sec.match.test(hay);
        if (hit && sec.id !== "all") used.add(a.id);
        return sec.id === "all" ? true : hit;
      });
      if (sec.id === "all" || agents.length) {
        result.push({ title: sec.title, agents: sec.id === "all" ? items : agents });
      }
    }
    return result;
  }, [items]);

  const aeoAgent = useMemo(
    () => items.find((a) => /aeo/i.test(`${a.id} ${a.name} ${a.category}`)),
    [items],
  );

  async function onToggle(agent: AgentHubMarketplaceAgent) {
    setBusyId(agent.id);
    try {
      if (agent.enabled) await deactivateMarketplaceAgent(agent.id);
      else await activateMarketplaceAgent(agent.id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Marketplace update failed"));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/agent-hub/agents"
            className="inline-flex h-9 items-center rounded-[6px] border border-line-strong bg-white px-3.5 text-sm"
          >
            All agents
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

        {aeoAgent ? (
          <section className="rounded-[10px] border border-line bg-gradient-to-br from-bg-muted/50 to-white p-5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-text-soft">
              Featured
            </p>
            <h2 className="text-lg font-semibold text-text">{aeoAgent.name}</h2>
            <p className="mt-1 text-sm text-text-muted">{aeoAgent.description}</p>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                disabled={busyId === aeoAgent.id}
                onClick={() => void onToggle(aeoAgent)}
                className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                {aeoAgent.enabled ? "Manage" : "Activate"}
              </button>
              <Link
                href={`/app/agent-hub/marketplace/${aeoAgent.id}`}
                className="inline-flex h-9 items-center rounded-[6px] border border-line px-4 text-sm font-semibold"
              >
                Open
              </Link>
            </div>
          </section>
        ) : null}

        {sections.map((sec) =>
          sec.agents.length ? (
            <section key={sec.title}>
              <h2 className="mb-3 text-sm font-semibold text-text">{sec.title}</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {sec.agents.map((agent) => (
                  <AgentCard
                    key={agent.id}
                    agent={agent}
                    busy={busyId === agent.id}
                    onToggle={(a) => void onToggle(a)}
                  />
                ))}
              </div>
            </section>
          ) : null,
        )}

        {!items.length ? (
          <p className="text-sm text-text-soft">No marketplace agents available yet.</p>
        ) : null}
      </div>
    </HubShell>
  );
}