"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { ApiError } from "@/lib/api/client";
import {
  buildBlankGraph,
  definitionFromGraph,
} from "@/components/workflows/flowModel";
import {
  definitionFromTemplate,
  templateFor,
} from "@/lib/agent-hub/workflowTemplates";
import { listHubAgents, type HubAgent } from "@/lib/api/agentHub";
import {
  createWorkflow,
  listWorkflows,
  publishWorkflow,
  type WorkflowItem,
} from "@/lib/api/workflows";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const TRIGGER_OPTIONS = [
  "contact.created",
  "contact.updated",
  "company.created",
  "deal.created",
  "deal.updated",
  "deal.stage_changed",
  "lead.created",
  "task.completed",
  "email.opened",
  "email.clicked",
  "manual",
];

function AgentHubWorkflowsInner() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const createParam = search.get("create");
  const templateId = search.get("template");
  const autoCreate = search.get("auto") === "1";
  const agenticHint = search.get("hint") === "agentic_step";
  const autoStarted = useRef(false);
  const [items, setItems] = useState<WorkflowItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [applying, setApplying] = useState(false);
  const [name, setName] = useState("New workflow");
  const [trigger, setTrigger] = useState(
    createParam && createParam !== "1" ? createParam : "contact.created",
  );
  const [agenticOpen, setAgenticOpen] = useState(agenticHint);
  const [hubAgents, setHubAgents] = useState<HubAgent[]>([]);
  const [agenticAgentId, setAgenticAgentId] = useState("");
  const [agenticPrompt, setAgenticPrompt] = useState(
    "Describe what this agent does in this workflow",
  );
  const [agenticName, setAgenticName] = useState("Agentic workflow");
  const [agenticTrigger, setAgenticTrigger] = useState("manual");

  const showCreate = Boolean(createParam) || Boolean(templateId);

  const loadAgents = useCallback(async () => {
    try {
      const res = await listHubAgents({ status: "active" });
      setHubAgents(res.items ?? []);
    } catch {
      setHubAgents([]);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadAgents();
  }, [ready, tenantId, loadAgents]);

  useEffect(() => {
    if (agenticHint) setAgenticOpen(true);
  }, [agenticHint]);

  const load = useCallback(async () => {
    try {
      const res = await listWorkflows();
      setItems(res.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load workflows"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (createParam && createParam !== "1") setTrigger(createParam);
    if (templateId) {
      const t = templateFor(templateId);
      if (t) {
        setName(t.name);
        setTrigger(t.trigger_type);
      }
    }
  }, [createParam, templateId]);

  async function applyTemplate(id: string, publish = false) {
    const template = templateFor(id);
    if (!template) {
      setError(`Unknown workflow template: ${id}`);
      return;
    }
    setBusy(true);
    setApplying(true);
    try {
      const definition = definitionFromTemplate(template);
      const res = await createWorkflow({
        name: template.name,
        description: template.description,
        trigger_type: template.trigger_type,
        definition,
      });
      if (publish) {
        await publishWorkflow(res.workflow.id);
      }
      router.replace(`/app/workflows/${res.workflow.id}`);
    } catch (err) {
      setError(errMessage(err, "Could not create workflow from template"));
      setBusy(false);
      setApplying(false);
    }
  }

  useEffect(() => {
    if (!ready || !tenantId) return;
    if (!autoCreate || !templateId || autoStarted.current) return;
    autoStarted.current = true;
    void applyTemplate(templateId, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, tenantId, autoCreate, templateId]);

  async function onCreate(publish = false) {
    if (templateId && templateFor(templateId)) {
      await applyTemplate(templateId, publish);
      return;
    }
    if (!name.trim()) return;
    setBusy(true);
    try {
      const g = buildBlankGraph();
      if (trigger && trigger !== "manual") {
        g.nodes = g.nodes.map((n) =>
          n.id === "trigger"
            ? {
                ...n,
                data: {
                  ...(n.data || {}),
                  kind: "trigger",
                  label: "Trigger",
                  subtitle: trigger,
                  triggerType: trigger,
                  triggerConfigured: true,
                },
              }
            : n,
        );
      }
      const definition = definitionFromGraph(trigger, g.nodes, g.edges);
      const res = await createWorkflow({
        name: name.trim(),
        trigger_type: trigger,
        definition,
      });
      if (publish) {
        await publishWorkflow(res.workflow.id);
      }
      router.replace(`/app/workflows/${res.workflow.id}`);
    } catch (err) {
      setError(errMessage(err, "Could not create workflow"));
      setBusy(false);
    }
  }

  async function onAddAgenticStep() {
    if (!agenticAgentId) {
      setError("Select an agent");
      return;
    }
    setBusy(true);
    try {
      const g = buildBlankGraph();
      if (agenticTrigger && agenticTrigger !== "manual") {
        g.nodes = g.nodes.map((n) =>
          n.id === "trigger"
            ? {
                ...n,
                data: {
                  ...(n.data || {}),
                  kind: "trigger",
                  label: "Trigger",
                  subtitle: agenticTrigger,
                  triggerType: agenticTrigger,
                  triggerConfigured: true,
                },
              }
            : n,
        );
      }
      const stepId = `agent-${Date.now()}`;
      g.nodes.push({
        id: stepId,
        type: "flowNode",
        position: { x: 320, y: 200 },
        data: {
          kind: "action",
          label: "Run AI agent",
          actionType: "agent.run",
          params: {
            agent_id: agenticAgentId,
            prompt: agenticPrompt.trim(),
          },
        },
      });
      g.edges.push({
        id: `e-${stepId}`,
        source: "trigger",
        target: stepId,
      });
      const definition = definitionFromGraph(agenticTrigger, g.nodes, g.edges);
      const res = await createWorkflow({
        name: agenticName.trim() || "Agentic workflow",
        trigger_type: agenticTrigger,
        definition,
      });
      router.replace(`/app/workflows/${res.workflow.id}?hint=agentic_step`);
    } catch (err) {
      setError(errMessage(err, "Could not create agentic workflow"));
      setBusy(false);
    }
  }

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/workflows"
            className="inline-flex h-9 items-center rounded-[6px] border border-line-strong bg-white px-3.5 text-sm"
          >
            Open flow editor
          </Link>
          <AgentHubCreateMenu />
        </>
      }
    >
      <div className="space-y-6 p-5 md:p-6">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}
        {applying ? (
          <p className="rounded-[8px] border border-line bg-bg-muted px-3 py-2 text-sm text-text">
            Creating workflow from suggestion and opening the editor…
          </p>
        ) : null}

        <section
          className={`rounded-[10px] border border-line p-4 ${showCreate ? "ring-2 ring-primary/30" : ""}`}
        >
          <h2 className="mb-1 text-sm font-semibold text-text">
            {templateId
              ? `Apply template: ${templateFor(templateId)?.name || templateId}`
              : "Create a predictable workflow"}
          </h2>
          <p className="mb-3 text-xs text-text-muted">
            {templateFor(templateId || "")?.description ||
              "Runs the steps you define. Uses the CRM event dispatcher after records change."}
          </p>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="h-9 flex-1 rounded-[6px] border border-line px-3 text-sm"
              placeholder="Workflow name"
            />
            <select
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
            >
              {TRIGGER_OPTIONS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onCreate(false)}
              className="h-9 rounded-[6px] border border-line px-3 text-sm"
            >
              Save draft
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onCreate(true)}
              className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
            >
              Create & publish
            </button>
          </div>
        </section>

        <section
          className={`rounded-[10px] border border-line p-4 ${
            agenticOpen ? "ring-2 ring-primary/30" : ""
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-text">Add an agentic step</h2>
            <button
              type="button"
              onClick={() => setAgenticOpen((v) => !v)}
              className="text-xs font-semibold text-info"
            >
              {agenticOpen ? "Hide" : "Show panel"}
            </button>
          </div>
          {agenticOpen ? (
            <div className="mt-3 space-y-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  value={agenticName}
                  onChange={(e) => setAgenticName(e.target.value)}
                  className="h-9 flex-1 rounded-[6px] border border-line px-3 text-sm"
                  placeholder="Workflow name"
                />
                <select
                  value={agenticTrigger}
                  onChange={(e) => setAgenticTrigger(e.target.value)}
                  className="h-9 rounded-[6px] border border-line bg-white px-3 text-sm"
                >
                  {TRIGGER_OPTIONS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <label className="block text-xs font-semibold text-text">
                Agent
                <select
                  value={agenticAgentId}
                  onChange={(e) => setAgenticAgentId(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm"
                >
                  <option value="">Select agent…</option>
                  {hubAgents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs font-semibold text-text">
                Describe what this agent does
                <textarea
                  value={agenticPrompt}
                  onChange={(e) => setAgenticPrompt(e.target.value)}
                  rows={3}
                  className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
                />
              </label>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onAddAgenticStep()}
                  className="inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
                >
                  Add agentic step
                </button>
                <Link
                  href="/app/agent-hub/agents/create"
                  className="inline-flex h-9 items-center rounded-[6px] border border-line px-4 text-sm font-semibold"
                >
                  Create new agent
                </Link>
              </div>
            </div>
          ) : (
            <p className="mt-1 text-xs text-text-muted">
              Select an existing agent or create one, then add an agentic step to a new workflow.
            </p>
          )}
        </section>

        <section>
          <h2 className="mb-3 text-sm font-semibold text-text">Your workflows</h2>
          <ul className="divide-y divide-line rounded-[10px] border border-line">
            {items.map((w) => (
              <li
                key={w.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/app/workflows/${w.id}`}
                      className="truncate text-sm font-medium text-info hover:underline"
                    >
                      {w.name}
                    </Link>
                    {w.created_in === "automation_ai" ? (
                      <span className="rounded-full bg-info/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-info">
                        AI
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-xs text-text-soft">
                    {w.trigger_type} ·{" "}
                    {w.status === "active" ? "Published" : "Unpublished"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {w.status !== "active" ? (
                    <button
                      type="button"
                      className="h-8 rounded-[6px] border border-line px-3 text-xs"
                      onClick={() => {
                        void (async () => {
                          try {
                            await publishWorkflow(w.id);
                            await load();
                          } catch (err) {
                            setError(errMessage(err, "Publish failed"));
                          }
                        })();
                      }}
                    >
                      Publish
                    </button>
                  ) : null}
                  <Link
                    href={`/app/workflows/${w.id}`}
                    className="text-xs font-medium text-text-muted hover:text-text"
                  >
                    Open canvas
                  </Link>
                </div>
              </li>
            ))}
            {!items.length ? (
              <li className="px-4 py-10 text-center text-sm text-text-soft">
                No workflows yet — create one above.
              </li>
            ) : null}
          </ul>
        </section>
      </div>
    </HubShell>
  );
}

export default function AgentHubWorkflowsPage() {
  return (
    <Suspense
      fallback={<div className="p-5 text-sm text-text-muted">Loading workflows…</div>}
    >
      <AgentHubWorkflowsInner />
    </Suspense>
  );
}
