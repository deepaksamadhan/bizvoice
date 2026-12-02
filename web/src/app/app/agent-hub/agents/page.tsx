"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ChevronDown, Inbox, Search, Sparkles, Store } from "lucide-react";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  activateMarketplaceAgent,
  deactivateMarketplaceAgent,
  duplicateHubAgent,
  getAgentHubMarketplace,
  listHubAgents,
  restoreHubAgent,
  softDeleteHubAgent,
  type AgentHubMarketplaceAgent,
  type HubAgent,
} from "@/lib/api/agentHub";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function healthLabel(agent: HubAgent): string {
  if (agent.health) return agent.health;
  if (agent.hub_status === "deleted") return "Deleted";
  if (agent.hub_status === "active" && agent.is_active) return "Healthy";
  if (agent.hub_status === "draft") return "Unpublished";
  if (!agent.is_active || agent.hub_status === "inactive") return "Needs attention";
  return "—";
}

function AgentRowMore({
  agent,
  onError,
  onReload,
  deletedView,
}: {
  agent: HubAgent;
  onError: (m: string) => void;
  onReload: () => void;
  deletedView?: boolean;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  async function onClone() {
    setBusy(true);
    try {
      const copy = await duplicateHubAgent(agent.id);
      setOpen(false);
      router.push(`/app/agent-hub/agents/${copy.id}?mode=edit`);
    } catch (err) {
      onError(errMessage(err, "Clone failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete() {
    if (!window.confirm(`Delete ${agent.name}? You can restore it from Recently deleted.`)) return;
    setBusy(true);
    try {
      await softDeleteHubAgent(agent.id);
      setOpen(false);
      await onReload();
    } catch (err) {
      onError(errMessage(err, "Could not delete agent"));
    } finally {
      setBusy(false);
    }
  }

  async function onRestore() {
    setBusy(true);
    try {
      await restoreHubAgent(agent.id);
      setOpen(false);
      await onReload();
    } catch (err) {
      try {
        const { updateHubAgent } = await import("@/lib/api/agentHub");
        await updateHubAgent(agent.id, { hub_status: "draft", is_active: false });
        setOpen(false);
        await onReload();
      } catch (err2) {
        onError(errMessage(err2, "Could not restore agent"));
      }
    } finally {
      setBusy(false);
    }
  }

  if (deletedView) {
    return (
      <button
        type="button"
        disabled={busy}
        onClick={() => void onRestore()}
        className="h-8 rounded-[6px] border border-line px-3 text-xs font-semibold"
      >
        Restore
      </button>
    );
  }

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-8 items-center gap-1 rounded-[6px] border border-line px-2 text-xs font-semibold"
        disabled={busy}
      >
        More
        <ChevronDown className="h-3 w-3" />
      </button>
      {open ? (
        <div className="absolute right-0 z-20 mt-1 w-44 rounded-[8px] border border-line bg-white py-1 shadow-lg">
          <Link
            href={`/app/agent-hub/inbox?agent=${encodeURIComponent(agent.id)}`}
            className="block px-3 py-2 text-xs hover:bg-bg-muted"
            onClick={() => setOpen(false)}
          >
            Run
          </Link>
          <button
            type="button"
            className="w-full px-3 py-2 text-left text-xs hover:bg-bg-muted"
            onClick={() => void onClone()}
          >
            Clone
          </button>
          <Link
            href={`/app/agent-hub/agents/${agent.id}?mode=test`}
            className="block px-3 py-2 text-xs hover:bg-bg-muted"
            onClick={() => setOpen(false)}
          >
            Open run history
          </Link>
          <Link
            href={`/app/agent-hub/agents/${agent.id}?mode=test`}
            className="block px-3 py-2 text-xs hover:bg-bg-muted"
            onClick={() => setOpen(false)}
          >
            View performance
          </Link>
          <button
            type="button"
            className="w-full px-3 py-2 text-left text-xs text-orange hover:bg-bg-muted"
            onClick={() => void onDelete()}
          >
            Delete
          </button>
        </div>
      ) : null}
    </div>
  );
}

function AgentHubAgentsInner() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const tabMarketplace = search.get("tab") === "marketplace";
  const wantCreate = search.get("create") === "1";

  const [view, setView] = useState<"all" | "mine" | "inactive" | "deleted">("all");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [agents, setAgents] = useState<HubAgent[]>([]);
  const [marketplace, setMarketplace] = useState<AgentHubMarketplaceAgent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [mpBusy, setMpBusy] = useState<string | null>(null);

  useEffect(() => {
    if (wantCreate) router.replace("/app/agent-hub/agents/create");
  }, [wantCreate, router]);

  const loadAgents = useCallback(async () => {
    try {
      const res = await listHubAgents({
        q: q.trim() || undefined,
        status:
          view === "inactive"
            ? "inactive"
            : view === "deleted"
              ? undefined
              : status || undefined,
        view:
          view === "mine"
            ? "created_by_me"
            : view === "deleted"
              ? "deleted"
              : undefined,
      });
      let items = res.items ?? [];
      if (view === "inactive") {
        items = items.filter(
          (a) => a.hub_status === "inactive" || !a.is_active,
        );
      }
      if (view === "all") {
        items = items.filter((a) => a.hub_status !== "deleted");
      }
      setAgents(items);
      setError(null);
    } catch (err) {
      setAgents([]);
      setError(errMessage(err, "Failed to load agents"));
    } finally {
      setLoaded(true);
    }
  }, [q, status, view]);

  const loadMarketplace = useCallback(async () => {
    try {
      const res = await getAgentHubMarketplace();
      setMarketplace(res.items ?? []);
    } catch {
      setMarketplace([]);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadAgents();
    void loadMarketplace();
  }, [ready, tenantId, loadAgents, loadMarketplace]);

  async function onToggleMarketplace(agent: AgentHubMarketplaceAgent) {
    setMpBusy(agent.id);
    try {
      if (agent.enabled) await deactivateMarketplaceAgent(agent.id);
      else await activateMarketplaceAgent(agent.id);
      await loadMarketplace();
      await loadAgents();
    } catch (err) {
      setError(errMessage(err, "Marketplace update failed"));
    } finally {
      setMpBusy(null);
    }
  }

  const showEmpty = loaded && !tabMarketplace && !agents.length && !q && !status;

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
      <div className="space-y-5 p-5 md:p-6">
        {error ? (
          <p className="rounded-[8px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        {/* Sub-views */}
        <div className="flex flex-wrap items-center gap-2 border-b border-line pb-2">
          {(
            [
              ["all", "All agents"],
              ["mine", "Created by me"],
              ["inactive", "Recently inactive"],
              ["deleted", "Recently deleted"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setView(id);
                router.replace("/app/agent-hub/agents");
              }}
              className={`rounded-[6px] px-3 py-1.5 text-sm font-medium ${
                !tabMarketplace && view === id
                  ? "bg-slate-900 text-white"
                  : "text-text-muted hover:bg-bg-muted"
              }`}
            >
              {label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => router.replace("/app/agent-hub/agents?tab=marketplace")}
            className={`rounded-[6px] px-3 py-1.5 text-sm font-medium ${
              tabMarketplace
                ? "bg-slate-900 text-white"
                : "text-text-muted hover:bg-bg-muted"
            }`}
          >
            Marketplace
          </button>
          <Link
            href="/app/agent-hub/marketplace"
            className="rounded-[6px] px-3 py-1.5 text-sm font-medium text-info hover:bg-bg-muted"
          >
            Explore all
          </Link>
          <Link
            href="/app/agent-hub/agents/create"
            className="ml-auto inline-flex h-9 items-center rounded-[6px] bg-primary px-3.5 text-sm font-bold text-white"
          >
            Create agent
          </Link>
        </div>

        {tabMarketplace ? (
          <section className="space-y-4">
            <p className="text-sm text-text-muted">
              Activate outcome agents, then open their landing to continue into
              workflows and workspaces.
            </p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {marketplace.map((agent) => (
                <div
                  key={agent.id}
                  className="flex flex-col rounded-[10px] border border-line bg-white p-4"
                >
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <p className="text-sm font-semibold">{agent.name}</p>
                    <StatusPill tone={agent.enabled ? "success" : "muted"}>
                      {agent.enabled ? "Active" : "Ready"}
                    </StatusPill>
                  </div>
                  <p className="flex-1 text-xs text-text-muted">{agent.description}</p>
                  <p className="mt-2 text-xs font-medium text-info">
                    {agent.metric_label}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={mpBusy === agent.id}
                      onClick={() => void onToggleMarketplace(agent)}
                      className="h-8 rounded-[6px] border border-line px-3 text-xs font-semibold disabled:opacity-50"
                    >
                      {agent.enabled ? "Deactivate" : "Activate"}
                    </button>
                    <Link
                      href={`/app/agent-hub/marketplace/${agent.id}`}
                      className="inline-flex h-8 items-center rounded-[6px] bg-primary px-3 text-xs font-bold text-white"
                    >
                      Open landing
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : showEmpty ? (
          <section className="grid gap-6 rounded-[12px] border border-line bg-white p-8 md:grid-cols-[1.2fr_0.8fr] md:items-center md:p-10">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight text-text">
                Scale your impact with agents
              </h2>
              <p className="mt-2 text-sm text-text-muted">
                Agents use AI to handle tasks for you across BizVoice. Tell your
                agent what you want to achieve, and it will handle the rest.
              </p>
              <ul className="mt-5 space-y-2 text-sm text-text-muted">
                <li className="flex gap-2">
                  <span className="text-primary">→</span>
                  Automate tasks and decisions so you can focus on growing your
                  business.
                </li>
                <li className="flex gap-2">
                  <span className="text-primary">→</span>
                  Agents can generate content, summarize notes, and update
                  records from customizable instructions.
                </li>
                <li className="flex gap-2">
                  <span className="text-primary">→</span>
                  Get detailed insights from CRM and connected tools in one
                  place.
                </li>
              </ul>
              <div className="mt-6 flex flex-wrap gap-2">
                <Link
                  href="/app/agent-hub/agents/create"
                  className="inline-flex h-10 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
                >
                  Create agent
                </Link>
                <button
                  type="button"
                  onClick={() =>
                    router.replace("/app/agent-hub/agents?tab=marketplace")
                  }
                  className="inline-flex h-10 items-center gap-1.5 rounded-[6px] border border-line px-4 text-sm font-semibold"
                >
                  <Store className="h-4 w-4" />
                  Browse Marketplace
                </button>
              </div>
            </div>
            <div className="mx-auto flex h-48 w-48 items-center justify-center rounded-full bg-gradient-to-br from-rose-200 via-violet-200 to-orange-200">
              <div className="flex h-24 w-24 items-center justify-center rounded-[20px] bg-white/80 shadow-sm">
                <Sparkles className="h-10 w-10 text-[#ff7a59]" />
              </div>
            </div>
          </section>
        ) : (
          <section className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="h-9 rounded-[6px] border border-line bg-white px-2 text-sm"
              >
                <option value="">Status</option>
                <option value="draft">Unpublished</option>
                <option value="active">Published</option>
                <option value="inactive">Inactive</option>
              </select>
              <div className="flex h-9 min-w-[220px] flex-1 items-center gap-2 rounded-[6px] border border-line bg-white px-2">
                <Search className="h-3.5 w-3.5 text-text-soft" />
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Search agents"
                  className="h-full w-full text-sm outline-none"
                />
              </div>
            </div>

            <div className="overflow-hidden rounded-[10px] border border-line bg-white">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line bg-bg-muted/40 text-[11px] uppercase tracking-wide text-text-soft">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Name</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Health</th>
                    <th className="px-4 py-3 font-semibold">Credits/Month</th>
                    <th className="px-4 py-3 font-semibold">Runs/Month</th>
                    <th className="px-4 py-3 font-semibold">Last run</th>
                    <th className="px-4 py-3 font-semibold">Updated On</th>
                    <th className="px-4 py-3 font-semibold" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {agents.map((a) => (
                    <tr key={a.id} className="hover:bg-bg-muted/40">
                      <td className="px-4 py-3">
                        <Link
                          href={`/app/agent-hub/agents/${a.id}?mode=edit`}
                          className="font-semibold text-text hover:text-primary"
                        >
                          {a.name}
                        </Link>
                        <p className="text-xs text-text-muted">
                          {a.description || a.objective || "—"}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <StatusPill
                          tone={
                            a.hub_status === "active" ? "success" : "muted"
                          }
                        >
                          {a.hub_status === "active"
                            ? "Published"
                            : a.hub_status === "draft"
                              ? "Unpublished"
                              : a.hub_status}
                        </StatusPill>
                      </td>
                      <td className="px-4 py-3 text-xs text-text-muted">
                        {healthLabel(a)}
                      </td>
                      <td className="px-4 py-3 text-xs tabular-nums text-text-muted">
                        {a.credits_month != null ? a.credits_month : "—"}
                      </td>
                      <td className="px-4 py-3 text-xs tabular-nums text-text-muted">
                        {a.runs_month != null ? a.runs_month : "—"}
                      </td>
                      <td className="px-4 py-3 text-xs text-text-muted">
                        {a.last_run_at
                          ? new Date(a.last_run_at).toLocaleString()
                          : "—"}
                      </td>
                      <td className="px-4 py-3 text-xs text-text-muted">
                        {a.created_at
                          ? new Date(a.created_at).toLocaleString()
                          : "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="flex items-center justify-end gap-2">
                          {view !== "deleted" ? (
                            <Link
                              href={`/app/agent-hub/agents/${a.id}?mode=edit`}
                              className="text-xs font-semibold text-info"
                            >
                              Edit
                            </Link>
                          ) : null}
                          <AgentRowMore
                            agent={a}
                            onError={setError}
                            onReload={loadAgents}
                            deletedView={view === "deleted"}
                          />
                        </div>
                      </td>
                    </tr>
                  ))}
                  {!agents.length ? (
                    <tr>
                      <td
                        colSpan={9}
                        className="px-4 py-10 text-center text-sm text-text-soft"
                      >
                        No agents match these filters.
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </HubShell>
  );
}

export default function AgentHubAgentsPage() {
  return (
    <Suspense fallback={<div className="p-5 text-sm text-text-muted">Loading…</div>}>
      <AgentHubAgentsInner />
    </Suspense>
  );
}
