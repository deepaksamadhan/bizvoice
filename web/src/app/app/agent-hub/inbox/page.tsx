"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ChevronDown,
  Inbox,
  MoreHorizontal,
  Search,
} from "lucide-react";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  INBOX_OWNER_OPTIONS,
  INBOX_SOURCE_OPTIONS,
  INBOX_STATUS_FILTERS,
  estimatedCredits,
  inboxStatusLabel,
} from "@/lib/agent-hub/builderCatalog";
import {
  exportAgentExecution,
  listAgentExecutions,
  listHubAgents,
  patchAgentExecution,
  runHubAgent,
  type AgentExecution,
  type HubAgent,
} from "@/lib/api/agentHub";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type ActivityStep = {
  id?: string;
  kind?: string;
  label?: string;
  detail?: string | null;
};

type PendingFilters = {
  unread: boolean;
  status: string;
  agent_id: string;
  source: string;
  owner: string;
  q: string;
};

const DEFAULT_FILTERS: PendingFilters = {
  unread: false,
  status: "",
  agent_id: "",
  source: "",
  owner: "",
  q: "",
};

function outputText(ex: AgentExecution | null): string {
  if (!ex?.output_json) return ex?.error || "No output yet.";
  const oj = ex.output_json;
  if (typeof oj.text === "string") return oj.text;
  if (typeof oj.summary === "string") return oj.summary;
  const outputs = oj.outputs;
  if (Array.isArray(outputs) && outputs.length) {
    return outputs
      .map((o) =>
        typeof o === "object" && o && "proposed" in o
          ? String((o as { proposed?: string }).proposed ?? "")
          : JSON.stringify(o),
      )
      .filter(Boolean)
      .join("\n\n");
  }
  return JSON.stringify(oj, null, 2);
}

function AgentHubInboxInner() {
  const { ready, tenantId } = useAuth();
  const search = useSearchParams();
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [agents, setAgents] = useState<HubAgent[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [applied, setApplied] = useState<PendingFilters>({ ...DEFAULT_FILTERS });
  const [pending, setPending] = useState<PendingFilters>({ ...DEFAULT_FILTERS });
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [runOpen, setRunOpen] = useState(false);
  const [runSearch, setRunSearch] = useState("");
  const [runAgent, setRunAgent] = useState<HubAgent | null>(null);
  const [runPrompt, setRunPrompt] = useState("");
  const [runBusy, setRunBusy] = useState(false);
  const [outputMode, setOutputMode] = useState<"readable" | "text">("readable");
  const [refine, setRefine] = useState("");
  const [refineNotes, setRefineNotes] = useState<string[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameTitle, setRenameTitle] = useState("");
  const filterRef = useRef<HTMLDivElement>(null);
  const runRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const selected = useMemo(
    () => executions.find((e) => e.id === selectedId) ?? null,
    [executions, selectedId],
  );

  const loadAgents = useCallback(async () => {
    try {
      const res = await listHubAgents({ status: "active" });
      setAgents(res.items ?? []);
    } catch {
      setAgents([]);
    }
  }, []);

  const loadExecutions = useCallback(async () => {
    try {
      const ownerParam =
        applied.owner === "me" || applied.owner === "shared"
          ? applied.owner
          : applied.owner === "all"
            ? "all"
            : undefined;
      const res = await listAgentExecutions({
        status: applied.status || undefined,
        agent_id: applied.agent_id || undefined,
        unread: applied.unread ? true : undefined,
        q: applied.q.trim() || undefined,
        owner: ownerParam,
      });
      let items = res.items ?? [];
      if (applied.source) {
        items = items.filter(
          (e) =>
            (e.source || e.trigger_type || "")
              .toLowerCase()
              .includes(applied.source.toLowerCase().replace(/\s+/g, "_")) ||
            (e.source || "").toLowerCase() === applied.source.toLowerCase(),
        );
      }
      setExecutions(items);
      setError(null);
      if (items.length && !items.some((i) => i.id === selectedId)) {
        setSelectedId(items[0].id);
      }
    } catch (err) {
      setExecutions([]);
      if (err instanceof ApiError && err.status === 404) {
        setError(null);
      } else {
        setError(errMessage(err, "Failed to load agent executions"));
      }
    }
  }, [applied, selectedId]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadAgents();
  }, [ready, tenantId, loadAgents]);

  useEffect(() => {
    const aid = search.get("agent");
    if (!aid || !agents.length) return;
    const a = agents.find((x) => x.id === aid);
    if (a) setRunAgent(a);
  }, [search, agents]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadExecutions();
  }, [ready, tenantId, loadExecutions]);

  useEffect(() => {
    if (!filtersOpen) return;
    function onDoc(e: MouseEvent) {
      if (!filterRef.current?.contains(e.target as Node)) setFiltersOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [filtersOpen]);

  useEffect(() => {
    if (!runOpen) return;
    function onDoc(e: MouseEvent) {
      if (!runRef.current?.contains(e.target as Node)) setRunOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [runOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    function onDoc(e: MouseEvent) {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [menuOpen]);

  const filteredRunAgents = useMemo(() => {
    const q = runSearch.trim().toLowerCase();
    if (!q) return agents;
    return agents.filter(
      (a) =>
        a.name.toLowerCase().includes(q) ||
        (a.description?.toLowerCase().includes(q) ?? false),
    );
  }, [agents, runSearch]);

  async function onRunAgent() {
    if (!runAgent) return;
    setRunBusy(true);
    try {
      const ex = await runHubAgent(runAgent.id, {
        prompt: runPrompt.trim() || undefined,
        inputs: runPrompt.trim() ? { prompt: runPrompt.trim() } : undefined,
        trigger_type: "inbox",
      });
      setRunOpen(false);
      setRunAgent(null);
      setRunPrompt("");
      await loadExecutions();
      setSelectedId(ex.id);
    } catch (err) {
      setError(errMessage(err, "Could not run agent"));
    } finally {
      setRunBusy(false);
    }
  }

  async function onApproveReject(id: string, status: string) {
    setBusyId(id);
    try {
      await patchAgentExecution(id, { status });
      await loadExecutions();
    } catch (err) {
      setError(errMessage(err, "Could not update execution"));
    } finally {
      setBusyId(null);
    }
  }

  function printExecutionPdf(ex: AgentExecution) {
    const steps = Array.isArray(ex.output_json?.activity)
      ? (ex.output_json.activity as ActivityStep[])
      : [];
    const html = `<!DOCTYPE html><html><head><title>${ex.title || "Agent run"}</title>
      <style>body{font-family:system-ui,sans-serif;padding:24px;max-width:720px;margin:0 auto}
      h1{font-size:18px} pre{white-space:pre-wrap;font-size:13px}</style></head><body>
      <h1>${ex.title || ex.agent_name || "Agent run"}</h1>
      <p>Status: ${ex.status}</p>
      ${steps.length ? `<h2>Thinking steps</h2><ul>${steps.map((s) => `<li><strong>${s.label || s.kind}</strong> ${s.detail || ""}</li>`).join("")}</ul>` : ""}
      <h2>Output</h2><pre>${outputText(ex).replace(/</g, "&lt;")}</pre>
      </body></html>`;
    const w = window.open("", "_blank");
    if (!w) return;
    w.document.write(html);
    w.document.close();
    w.focus();
    w.print();
  }

  async function onShare() {
    if (!selected) return;
    const vis = window.prompt(
      "Visibility: private, tenant, or shared",
      selected.visibility || "private",
    );
    if (!vis) return;
    if (!["private", "tenant", "shared"].includes(vis.trim().toLowerCase())) {
      setError("Visibility must be private, tenant, or shared");
      return;
    }
    setBusyId(selected.id);
    try {
      await patchAgentExecution(selected.id, {
        visibility: vis.trim().toLowerCase(),
      });
      await loadExecutions();
    } catch (err) {
      setError(errMessage(err, "Could not update share settings"));
    } finally {
      setBusyId(null);
    }
  }

  async function onExport() {
    if (!selected) return;
    setMenuOpen(false);
    try {
      const exported = await exportAgentExecution(selected.id);
      if (exported instanceof Blob) {
        const url = URL.createObjectURL(exported);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${selected.title || "agent-run"}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        return;
      }
      if (exported.content) {
        const type = exported.content_type || "text/plain";
        const blob = new Blob([exported.content], { type });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = exported.filename || "agent-run-export";
        a.click();
        URL.revokeObjectURL(url);
        return;
      }
    } catch {
      /* fall back to print */
    }
    printExecutionPdf(selected);
  }

  async function onRename() {
    if (!selected || !renameTitle.trim()) return;
    setBusyId(selected.id);
    try {
      await patchAgentExecution(selected.id, { title: renameTitle.trim() });
      setRenameOpen(false);
      await loadExecutions();
    } catch (err) {
      setError(errMessage(err, "Rename failed"));
    } finally {
      setBusyId(null);
    }
  }

  const activity = useMemo(() => {
    const steps = selected?.output_json?.activity;
    return Array.isArray(steps) ? (steps as ActivityStep[]) : [];
  }, [selected]);

  const sources = useMemo(() => {
    const s = selected?.output_json?.sources;
    return Array.isArray(s) ? s : [];
  }, [selected]);

  const outputs = useMemo(() => {
    const o = selected?.output_json?.outputs;
    return Array.isArray(o) ? o : [];
  }, [selected]);

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={<AgentHubCreateMenu />}
    >
      <div className="flex h-[calc(100vh-8rem)] flex-col p-5 md:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs text-text-soft">Agent Hub &gt; Agent Inbox</p>
            <h2 className="flex items-center gap-2 text-base font-semibold text-text">
              <Inbox className="h-4 w-4 text-text-muted" />
              Agent Inbox
            </h2>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative" ref={runRef}>
              <button
                type="button"
                onClick={() => setRunOpen((v) => !v)}
                className="inline-flex h-9 items-center gap-1.5 rounded-[6px] bg-primary px-3.5 text-sm font-bold text-white"
              >
                Run Agents
                <ChevronDown className="h-4 w-4" />
              </button>
              {runOpen ? (
                <div className="absolute right-0 z-30 mt-2 w-[280px] rounded-[10px] border border-line bg-white shadow-lg">
                  <div className="border-b border-line p-2">
                    <div className="flex items-center gap-2 rounded-[6px] border border-line px-2">
                      <Search className="h-3.5 w-3.5 text-text-soft" />
                      <input
                        value={runSearch}
                        onChange={(e) => setRunSearch(e.target.value)}
                        placeholder="Search agents…"
                        className="h-8 w-full text-sm outline-none"
                      />
                    </div>
                  </div>
                  <p className="px-3 py-2 text-[11px] font-semibold uppercase tracking-wide text-text-soft">
                    Your Agents
                  </p>
                  <ul className="max-h-48 overflow-y-auto">
                    {filteredRunAgents.map((a) => (
                      <li key={a.id}>
                        <button
                          type="button"
                          onClick={() => {
                            setRunAgent(a);
                            setRunOpen(false);
                          }}
                          className="w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        >
                          {a.name}
                        </button>
                      </li>
                    ))}
                    {!filteredRunAgents.length ? (
                      <li className="px-3 py-4 text-center text-xs text-text-soft">
                        No agents yet.
                      </li>
                    ) : null}
                  </ul>
                  <div className="border-t border-line px-3 py-2">
                    <p className="text-[11px] font-semibold uppercase text-text-soft">
                      More Agents
                    </p>
                    <Link
                      href="/app/agent-hub/marketplace"
                      className="mt-1 block text-sm font-medium text-info hover:underline"
                      onClick={() => setRunOpen(false)}
                    >
                      Browse the marketplace
                    </Link>
                  </div>
                </div>
              ) : null}
            </div>

            <div className="relative" ref={filterRef}>
              <button
                type="button"
                onClick={() => {
                  setPending({ ...applied });
                  setFiltersOpen((v) => !v);
                }}
                className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-line px-3 text-sm font-medium"
              >
                Filters
                <ChevronDown className="h-4 w-4" />
              </button>
              {filtersOpen ? (
                <div className="absolute right-0 z-30 mt-2 w-[320px] space-y-3 rounded-[10px] border border-line bg-white p-4 shadow-lg">
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={pending.unread}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, unread: e.target.checked }))
                      }
                    />
                    Unread messages
                  </label>
                  <label className="block text-xs text-text-muted">
                    Status
                    <select
                      value={pending.status}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, status: e.target.value }))
                      }
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm"
                    >
                      <option value="">Any</option>
                      {INBOX_STATUS_FILTERS.map((s) => (
                        <option key={s.label} value={s.value}>
                          {s.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-xs text-text-muted">
                    Agents
                    <select
                      value={pending.agent_id}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, agent_id: e.target.value }))
                      }
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm"
                    >
                      <option value="">Any</option>
                      {agents.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-xs text-text-muted">
                    Source
                    <select
                      value={pending.source}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, source: e.target.value }))
                      }
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm"
                    >
                      <option value="">Any</option>
                      {INBOX_SOURCE_OPTIONS.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-xs text-text-muted">
                    Owners
                    <select
                      value={pending.owner}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, owner: e.target.value }))
                      }
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm"
                    >
                      {INBOX_OWNER_OPTIONS.map((o) => (
                        <option key={o} value={o}>
                          {o}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-xs text-text-muted">
                    Search
                    <input
                      value={pending.q}
                      onChange={(e) =>
                        setPending((p) => ({ ...p, q: e.target.value }))
                      }
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm"
                    />
                  </label>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setPending({ ...DEFAULT_FILTERS });
                        setApplied({ ...DEFAULT_FILTERS });
                        setFiltersOpen(false);
                      }}
                      className="h-8 rounded-[6px] border border-line px-3 text-xs font-semibold"
                    >
                      Clear
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setApplied({ ...pending });
                        setFiltersOpen(false);
                      }}
                      className="h-8 rounded-[6px] bg-primary px-3 text-xs font-bold text-white"
                    >
                      Apply
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        {runAgent ? (
          <section className="mb-4 rounded-[10px] border border-line bg-white p-4">
            <p className="text-sm font-semibold">Run {runAgent.name}</p>
            <textarea
              value={runPrompt}
              onChange={(e) => setRunPrompt(e.target.value)}
              rows={3}
              placeholder="Describe what this run should do…"
              className="mt-2 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
            />
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                disabled={runBusy}
                onClick={() => void onRunAgent()}
                className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Run agent
              </button>
              <button
                type="button"
                onClick={() => {
                  setRunAgent(null);
                  setRunPrompt("");
                }}
                className="h-9 rounded-[6px] border border-line px-3 text-sm"
              >
                Cancel
              </button>
            </div>
          </section>
        ) : null}

        {error ? (
          <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <div className="flex min-h-0 flex-1 gap-4">
          <div className="w-full max-w-md shrink-0 overflow-y-auto rounded-[10px] border border-line bg-white">
            <ul className="divide-y divide-line">
              {executions.map((ex) => (
                <li key={ex.id}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedId(ex.id);
                      setRefineNotes([]);
                    }}
                    className={`w-full px-4 py-3 text-left ${
                      selectedId === ex.id ? "bg-bg-muted" : "hover:bg-bg-muted/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-semibold text-text">
                        {ex.title ||
                          ex.agent_name ||
                          ex.agent_id ||
                          "Agent run"}
                        {ex.unread ? (
                          <span className="ml-1.5 inline-block h-2 w-2 rounded-full bg-primary" />
                        ) : null}
                      </p>
                    </div>
                    <p className="mt-0.5 text-xs text-text-muted">
                      {ex.source || ex.trigger_type || "—"}
                    </p>
                    <StatusPill
                      tone={
                        ex.status === "failed"
                          ? "warn"
                          : ex.status === "succeeded" || ex.status === "completed"
                            ? "success"
                            : "info"
                      }
                    >
                      {inboxStatusLabel(ex.status)}
                    </StatusPill>
                  </button>
                </li>
              ))}
              {!executions.length ? (
                <li className="px-4 py-12 text-center">
                  <p className="text-sm font-semibold text-text">
                    Welcome to your Agent Inbox
                  </p>
                  <p className="mt-2 text-sm text-text-muted">
                    Your agent runs and their results will show up here…
                  </p>
                  <p className="mt-4 text-xs text-text-soft">
                    No agent executions found.
                  </p>
                </li>
              ) : null}
            </ul>
          </div>

          <div className="min-w-0 flex-1 overflow-y-auto rounded-[10px] border border-line bg-white p-4">
            {!selected ? (
              <p className="text-sm text-text-soft">Select a run to view details.</p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-base font-semibold text-text">
                      {selected.title || selected.agent_name || "Agent run"}
                    </h3>
                    <p className="text-xs text-text-muted">
                      {selected.source || selected.trigger_type || "—"} ·{" "}
                      {estimatedCredits(selected)}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <StatusPill tone="info">{inboxStatusLabel(selected.status)}</StatusPill>
                      {selected.visibility === "shared" ||
                      selected.shared_with_me ? (
                        <StatusPill tone="success">Shared</StatusPill>
                      ) : null}
                    </div>
                  </div>
                  <div className="relative" ref={menuRef}>
                    <button
                      type="button"
                      onClick={() => setMenuOpen((v) => !v)}
                      className="inline-flex h-8 w-8 items-center justify-center rounded-[6px] border border-line"
                      aria-label="More"
                    >
                      <MoreHorizontal className="h-4 w-4" />
                    </button>
                    {menuOpen ? (
                      <div className="absolute right-0 z-20 mt-1 w-40 rounded-[8px] border border-line bg-white py-1 shadow-lg">
                        <button
                          type="button"
                          className="w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                          onClick={() => {
                            setRenameTitle(selected.title || "");
                            setRenameOpen(true);
                            setMenuOpen(false);
                          }}
                        >
                          Rename
                        </button>
                        <button
                          type="button"
                          className="w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                          onClick={() => {
                            setMenuOpen(false);
                            void onShare();
                          }}
                        >
                          Share
                        </button>
                        <button
                          type="button"
                          className="w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                          onClick={() => void onExport()}
                        >
                          Export
                        </button>
                      </div>
                    ) : null}
                  </div>
                </div>

                {renameOpen ? (
                  <div className="mt-3 flex gap-2">
                    <input
                      value={renameTitle}
                      onChange={(e) => setRenameTitle(e.target.value)}
                      className="h-9 flex-1 rounded-[6px] border border-line px-2 text-sm"
                    />
                    <button
                      type="button"
                      disabled={busyId === selected.id}
                      onClick={() => void onRename()}
                      className="h-9 rounded-[6px] bg-primary px-3 text-xs font-bold text-white"
                    >
                      Save
                    </button>
                  </div>
                ) : null}

                {selected.status === "needs_approval" ? (
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      disabled={busyId === selected.id}
                      onClick={() => void onApproveReject(selected.id, "succeeded")}
                      className="h-8 rounded-[6px] bg-primary px-3 text-xs font-bold text-white"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={busyId === selected.id}
                      onClick={() => void onApproveReject(selected.id, "cancelled")}
                      className="h-8 rounded-[6px] border border-line px-3 text-xs font-semibold"
                    >
                      Reject
                    </button>
                  </div>
                ) : null}

                <div className="mt-4">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-text">Output</span>
                    <select
                      value={outputMode}
                      onChange={(e) =>
                        setOutputMode(e.target.value as "readable" | "text")
                      }
                      className="h-8 rounded-[6px] border border-line px-2 text-xs"
                    >
                      <option value="readable">Readable</option>
                      <option value="text">Text Output</option>
                    </select>
                  </div>
                  <div className="mt-2 rounded-[8px] border border-line bg-bg-muted/30 p-3 text-sm whitespace-pre-wrap">
                    {outputMode === "readable"
                      ? outputText(selected)
                      : JSON.stringify(selected.output_json, null, 2)}
                  </div>
                </div>

                {activity.length ? (
                  <div className="mt-4">
                    <p className="text-xs font-semibold text-text">Thinking steps</p>
                    <ul className="mt-2 space-y-2">
                      {activity.map((step, i) => (
                        <li key={step.id || i} className="text-sm">
                          <span className="font-medium">{step.label || step.kind}</span>
                          {step.detail ? (
                            <p className="text-xs text-text-muted">{step.detail}</p>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {outputs.length ? (
                  <div className="mt-4">
                    <p className="text-xs font-semibold text-text">Sources / outputs</p>
                    <ul className="mt-2 space-y-1 text-xs text-text-muted">
                      {outputs.map((o, i) => (
                        <li key={i}>{JSON.stringify(o)}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {sources.length ? (
                  <ul className="mt-2 space-y-1 text-xs text-text-muted">
                    {sources.map((s, i) => (
                      <li key={i}>{JSON.stringify(s)}</li>
                    ))}
                  </ul>
                ) : null}

                <label className="mt-4 block text-xs font-semibold text-text">
                  Refine
                  <textarea
                    value={refine}
                    onChange={(e) => setRefine(e.target.value)}
                    rows={2}
                    placeholder="Ask to refine this output…"
                    className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        const t = refine.trim();
                        if (t) {
                          setRefineNotes((n) => [...n, `Note: ${t}`]);
                          setRefine("");
                        }
                      }
                    }}
                  />
                </label>
                {refineNotes.length ? (
                  <ul className="mt-2 space-y-1 text-xs text-text-muted">
                    {refineNotes.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                ) : null}
              </>
            )}
          </div>
        </div>
      </div>
    </HubShell>
  );
}

export default function AgentHubInboxPage() {
  return (
    <Suspense
      fallback={
        <HubShell title="Agent Hub" tabs={AGENT_HUB_TABS} actions={<AgentHubCreateMenu />}>
          <div className="p-6 text-sm text-text-muted">Loading…</div>
        </HubShell>
      }
    >
      <AgentHubInboxInner />
    </Suspense>
  );
}