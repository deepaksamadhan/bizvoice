"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  Mic,
  Plus,
  Send,
  Sparkles,
  Table2,
  X,
} from "lucide-react";
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/Sheet";
import { ApiError } from "@/lib/api/client";
import {
  createAgentVersion,
  listAgentVersions,
  type AgentVersionItem,
} from "@/lib/api/platform";
import {
  getHubAgent,
  testHubAgent,
  updateHubAgent,
  type AgentExecution,
  type AgentPlan,
  type HubAgent,
} from "@/lib/api/agentHub";
import {
  BuilderSlidePanels,
  type BuilderPanel,
} from "@/components/agent-hub/BuilderSlidePanels";
import { RUN_FROM_OPTIONS } from "@/lib/agent-hub/builderCatalog";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type Mode = "edit" | "test";
type RunTab = "inputs" | "activity" | "outputs";

type ActivityStep = {
  id: string;
  kind: string;
  label: string;
  detail?: string | null;
  duration_ms?: number;
};

function initials(name: string) {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function HubAgentEditorInner() {
  const { ready, tenantId } = useAuth();
  const params = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const id = params.id;

  const [agent, setAgent] = useState<HubAgent | null>(null);
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [mode, setMode] = useState<Mode>(
    search.get("mode") === "test" ? "test" : "edit",
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [plan, setPlan] = useState<AgentPlan>({});
  const [chatInput, setChatInput] = useState("");
  const [chat, setChat] = useState<{ role: string; text: string }[]>([
    {
      role: "assistant",
      text: "I can help refine instructions, actions, and test inputs. Ask me to add context or change the goal.",
    },
  ]);

  const [activeRun, setActiveRun] = useState<AgentExecution | null>(null);
  const [runTab, setRunTab] = useState<RunTab>("activity");
  const [companyInput, setCompanyInput] = useState("");
  const [testBusy, setTestBusy] = useState(false);
  const [builderPanel, setBuilderPanel] = useState<BuilderPanel>(null);
  const [versionOpen, setVersionOpen] = useState(false);
  const [versions, setVersions] = useState<AgentVersionItem[]>([]);
  const [versionNote, setVersionNote] = useState("");
  const [versionBusy, setVersionBusy] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const res = await getHubAgent(id);
      setAgent(res.agent);
      setExecutions(res.executions ?? []);
      setName(res.agent.name);
      setDescription(res.agent.description || "");
      setInstructions(res.agent.system_prompt || "");
      setPlan(res.agent.plan || {});
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load agent"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId || !id) return;
    void load();
  }, [ready, tenantId, id, load]);

  const activity = useMemo(() => {
    const steps = activeRun?.output_json?.activity;
    return Array.isArray(steps) ? (steps as ActivityStep[]) : [];
  }, [activeRun]);

  const outputs = useMemo(() => {
    const o = activeRun?.output_json?.outputs;
    return Array.isArray(o) ? o : [];
  }, [activeRun]);

  async function loadVersions() {
    if (!id) return;
    try {
      const res = await listAgentVersions(id);
      setVersions(res.items ?? []);
    } catch {
      setVersions([]);
    }
  }

  async function onSaveVersion(note?: string) {
    if (!id) return;
    setVersionBusy(true);
    try {
      await createAgentVersion(id, {
        system_prompt: instructions,
        change_note: note || versionNote.trim() || "Manual save",
        config_json: { plan, system_prompt: instructions },
      });
      setVersionNote("");
      await loadVersions();
    } catch (err) {
      setError(errMessage(err, "Could not save version"));
    } finally {
      setVersionBusy(false);
    }
  }

  async function onSave(publish = false) {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await updateHubAgent(id, {
        name: name.trim(),
        description,
        system_prompt: instructions,
        plan,
        publish: publish || undefined,
        hub_status: publish ? "active" : undefined,
        is_active: publish ? true : undefined,
      });
      setAgent(updated);
      if (publish) {
        try {
          await createAgentVersion(id, {
            system_prompt: instructions,
            change_note: "Published",
            config_json: { plan, system_prompt: instructions },
          });
        } catch {
          /* version API may not map hub agent yet */
        }
      }
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Save failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onRunTest() {
    if (!id || !companyInput.trim()) {
      setError("Select an input (company) before running a test");
      return;
    }
    setTestBusy(true);
    setError(null);
    try {
      const ex = await testHubAgent(id, {
        prompt: `Enrich ${companyInput.trim()}`,
        inputs: { selected_companies: companyInput.trim() },
        simulated: true,
      });
      setActiveRun(ex);
      setRunTab("activity");
      setExecutions((prev) => [ex, ...prev]);
      await load();
    } catch (err) {
      setError(errMessage(err, "Test run failed"));
    } finally {
      setTestBusy(false);
    }
  }

  function onChatSend() {
    const text = chatInput.trim();
    if (!text) return;
    setChatInput("");
    setChat((c) => [...c, { role: "user", text }]);
    const lower = text.toLowerCase();
    if (lower.includes("approval")) {
      setPlan((p) => ({
        ...p,
        actions: (p.actions || []).map((a) => ({
          ...a,
          approval_required: true,
        })),
      }));
      setChat((c) => [
        ...c,
        {
          role: "assistant",
          text: "Marked write actions as approval required.",
        },
      ]);
      return;
    }
    if (lower.includes("instruction") || lower.includes("goal")) {
      setChat((c) => [
        ...c,
        {
          role: "assistant",
          text: "Edit the Instructions panel on the right, then Save. I kept your current role and goal intact.",
        },
      ]);
      return;
    }
    setChat((c) => [
      ...c,
      {
        role: "assistant",
        text: "Switch to Test to simulate a run, or edit Actions / Context / Inputs / Instructions in Edit mode.",
      },
    ]);
  }

  if (!ready) {
    return <div className="p-6 text-sm text-slate-500">Loading…</div>;
  }

  const unpublished = agent?.hub_status !== "active";

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col overflow-hidden bg-[#eef1f4]">
      <header className="flex h-12 shrink-0 items-center gap-3 bg-[#2d3e50] px-3 text-white">
        <button
          type="button"
          onClick={() => router.push("/app/agent-hub/agents")}
          className="inline-flex h-8 items-center gap-1 rounded-[4px] px-2 text-sm text-white/80 hover:bg-white/10"
        >
          <X className="h-4 w-4" />
          Exit
        </button>
        <div className="h-5 w-px bg-white/20" />
        <p className="truncate text-sm font-semibold">{name || "Agent"}</p>
        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={() => setMode("edit")}
            className={`h-8 rounded-[4px] px-3 text-xs font-semibold ${
              mode === "edit" ? "bg-white/15 text-white" : "text-white/70"
            }`}
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => setMode("test")}
            className={`h-8 rounded-[4px] px-3 text-xs font-semibold ${
              mode === "test" ? "bg-white/15 text-white" : "text-white/70"
            }`}
          >
            Test
          </button>
          <span className="ml-2 rounded-full bg-white/15 px-2.5 py-1 text-[11px] font-semibold text-white/90">
            {unpublished ? "Unpublished" : "Published"}
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onSave(false)}
            className="h-8 rounded-[4px] px-2 text-xs text-white/80 hover:bg-white/10"
          >
            Saved
          </button>
          <button
            type="button"
            onClick={() => {
              void loadVersions();
              setVersionOpen(true);
            }}
            className="h-8 rounded-[4px] px-2 text-xs text-white/80 hover:bg-white/10"
          >
            Version history
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onSave(true)}
            className="ml-1 h-8 rounded-[4px] bg-white/90 px-3.5 text-xs font-bold text-slate-900 disabled:opacity-50"
          >
            Publish
          </button>
        </div>
      </header>

      {error ? (
        <p className="border-b border-orange-100 bg-orange-50 px-4 py-2 text-sm text-orange-700">
          {error}
        </p>
      ) : null}

      <div className="flex min-h-0 flex-1">
        {/* Breeze */}
        <aside className="flex w-[300px] shrink-0 flex-col border-r border-slate-200 bg-white">
          <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2.5">
            <Sparkles className="h-4 w-4 text-[#ff7a59]" />
            <span className="text-sm font-semibold">Breeze</span>
          </div>
          <div className="flex-1 space-y-2 overflow-y-auto p-3">
            {chat.map((m, i) => (
              <div
                key={i}
                className={`rounded-[8px] px-2.5 py-2 text-xs leading-relaxed ${
                  m.role === "user" ? "bg-slate-900 text-white" : "bg-slate-50 text-slate-800"
                }`}
              >
                {m.text}
              </div>
            ))}
          </div>
          <div className="border-t border-slate-100 p-2">
            <div className="flex items-end gap-1 rounded-[8px] border border-slate-200 bg-slate-50 p-1">
              <Plus className="m-1.5 h-3.5 w-3.5 text-slate-400" />
              <textarea
                rows={2}
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="Ask Breeze Assistant or @ mention"
                className="flex-1 resize-none bg-transparent py-1.5 text-xs outline-none"
              />
              <Mic className="m-1.5 h-3.5 w-3.5 text-slate-400" />
              <button
                type="button"
                onClick={onChatSend}
                className="m-0.5 flex h-7 w-7 items-center justify-center rounded-full bg-slate-900 text-white"
              >
                <Send className="h-3 w-3" />
              </button>
            </div>
          </div>
        </aside>

        {mode === "edit" ? (
          <div className="min-w-0 flex-1 overflow-y-auto p-5">
            <div className="mx-auto max-w-3xl space-y-4">
              <div className="rounded-[12px] border border-slate-200 bg-white p-5">
                <div className="flex items-start gap-3">
                  <div className="flex h-12 w-12 items-center justify-center rounded-[10px] bg-[#f8d3c5] text-sm font-bold text-slate-800">
                    {initials(name || "AG")}
                  </div>
                  <div className="min-w-0 flex-1">
                    <input
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="w-full border-0 bg-transparent text-lg font-semibold text-slate-900 outline-none"
                    />
                    <input
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      className="mt-1 w-full border-0 bg-transparent text-sm text-slate-500 outline-none"
                      placeholder="Short description"
                    />
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setBuilderPanel("permissions")}
                    className="rounded-full border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                  >
                    Only admins can run
                    {plan.permissions?.only_admins_can_run ? " · on" : ""}
                  </button>
                  <button
                    type="button"
                    onClick={() => setBuilderPanel("permissions")}
                    className="rounded-full border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                  >
                    Set permissions
                  </button>
                  <button
                    type="button"
                    onClick={() => setBuilderPanel("permissions")}
                    className="rounded-full border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                  >
                    Add run limit
                    {plan.permissions?.run_limit != null
                      ? ` · ${plan.permissions.run_limit}`
                      : ""}
                  </button>
                  <span className="rounded-full border border-slate-200 px-2.5 py-1 text-[11px] text-slate-600">
                    No reports
                  </span>
                </div>
                <div className="mt-4">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Run from
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {RUN_FROM_OPTIONS.map((opt) => {
                      const active = (plan.run_from || []).includes(opt);
                      return (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => {
                            const cur = plan.run_from || [];
                            setPlan({
                              ...plan,
                              run_from: active
                                ? cur.filter((x) => x !== opt)
                                : [...cur, opt],
                            });
                          }}
                          className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                            active
                              ? "border-slate-900 bg-slate-900 text-white"
                              : "border-slate-200 text-slate-600"
                          }`}
                        >
                          {opt}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {(
                [
                  ["Actions", plan.actions || [], "actions"],
                  ["Context", plan.context || [], "context"],
                  ["Inputs", plan.inputs || [], "inputs"],
                ] as const
              ).map(([title, items, key]) => (
                <section
                  key={key}
                  className="rounded-[12px] border border-slate-200 bg-white p-4"
                >
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
                    <button
                      type="button"
                      className="text-xs font-semibold text-info"
                      onClick={() =>
                        setBuilderPanel(
                          key === "actions"
                            ? "action"
                            : key === "context"
                              ? "context"
                              : "input",
                        )
                      }
                    >
                      + Add {title.slice(0, -1).toLowerCase()}
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {items.map((item) => (
                      <span
                        key={item.id}
                        className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium"
                      >
                        {item.label}
                        {item.approval_required ? (
                          <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                            Approval required
                          </span>
                        ) : null}
                      </span>
                    ))}
                    {!items.length ? (
                      <p className="text-xs text-slate-400">None yet</p>
                    ) : null}
                  </div>
                </section>
              ))}

              <section className="rounded-[12px] border border-slate-200 bg-white p-4">
                <h3 className="mb-2 text-sm font-semibold text-slate-900">
                  Instructions
                </h3>
                <textarea
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  rows={14}
                  className="w-full rounded-[8px] border border-slate-200 px-3 py-2 font-mono text-xs leading-relaxed outline-none focus:border-slate-400"
                />
                <div className="mt-3 flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onSave(false)}
                    className="h-9 rounded-[6px] border border-slate-200 px-3 text-sm font-medium disabled:opacity-50"
                  >
                    Save draft
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onSave(true)}
                    className="h-9 rounded-[6px] bg-[#2e475d] px-3 text-sm font-bold text-white disabled:opacity-50"
                  >
                    Publish
                  </button>
                </div>
              </section>
            </div>
          </div>
        ) : (
          <>
            {/* Test runs column */}
            <div className="flex w-[280px] shrink-0 flex-col border-r border-slate-200 bg-white">
              <div className="border-b border-slate-100 px-3 py-3">
                <p className="text-sm font-semibold">Test runs</p>
                <div className="mt-2 grid grid-cols-2 gap-1 text-[11px] text-slate-500">
                  <span>Started: {executions.length}</span>
                  <span>
                    Done:{" "}
                    {executions.filter((e) => e.status === "succeeded").length}
                  </span>
                  <span>
                    Error:{" "}
                    {executions.filter((e) => e.status === "failed").length}
                  </span>
                  <span>Action needed: 0</span>
                </div>
              </div>
              <ul className="flex-1 overflow-y-auto p-2">
                {executions.map((ex) => (
                  <li key={ex.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveRun(ex);
                        setRunTab("activity");
                      }}
                      className={`mb-1 w-full rounded-[8px] border px-2.5 py-2 text-left ${
                        activeRun?.id === ex.id
                          ? "border-slate-900 bg-slate-50"
                          : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <p className="text-xs font-semibold text-slate-900">
                        {ex.status === "succeeded" ? "Done" : ex.status}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {ex.created_at
                          ? new Date(ex.created_at).toLocaleString()
                          : ""}
                      </p>
                    </button>
                  </li>
                ))}
                {!executions.length ? (
                  <li className="px-2 py-8 text-center text-xs text-slate-400">
                    No test runs in the last 30 days
                  </li>
                ) : null}
              </ul>
              <div className="border-t border-slate-100 p-2">
                <button
                  type="button"
                  onClick={() => {
                    setActiveRun(null);
                    setCompanyInput("");
                  }}
                  className="h-9 w-full rounded-[6px] border border-slate-200 text-xs font-semibold"
                >
                  New test
                </button>
              </div>
            </div>

            {/* Test workspace */}
            <div className="min-w-0 flex-1 overflow-y-auto p-5">
              {!activeRun ? (
                <div className="mx-auto max-w-lg rounded-[12px] border border-slate-200 bg-white p-5">
                  <div className="flex items-start gap-3">
                    <div className="flex h-11 w-11 items-center justify-center rounded-[10px] bg-[#f8d3c5] text-sm font-bold">
                      {initials(name || "AG")}
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900">{name}</p>
                      <p className="text-sm text-slate-500">{description}</p>
                    </div>
                  </div>
                  <div className="mt-4 rounded-[8px] border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    Test runs are simulated. No credits are consumed and CRM
                    writes are not applied.
                  </div>
                  <label className="mt-4 block space-y-1.5">
                    <span className="text-xs font-semibold text-slate-600">
                      Selected Companies *
                    </span>
                    <input
                      value={companyInput}
                      onChange={(e) => setCompanyInput(e.target.value)}
                      placeholder="Select or type a company name"
                      className="h-10 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
                    />
                  </label>
                  <button
                    type="button"
                    disabled={testBusy}
                    onClick={() => void onRunTest()}
                    className="mt-4 h-10 w-full rounded-[6px] bg-[#2e475d] text-sm font-bold text-white disabled:opacity-50"
                  >
                    Run test
                  </button>
                </div>
              ) : (
                <div className="mx-auto max-w-3xl rounded-[12px] border border-slate-200 bg-white">
                  <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#f8d3c5] text-[10px] font-bold">
                        {initials(name || "AG")}
                      </div>
                      <div>
                        <p className="text-sm font-semibold">{name}</p>
                        <p className="text-[11px] text-slate-500">
                          Simulated test · {activeRun.status}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveRun(null)}
                      className="text-xs font-semibold text-slate-600"
                    >
                      Stop
                    </button>
                  </div>
                  <div className="flex justify-center gap-6 border-b border-slate-100 px-4">
                    {(["inputs", "activity", "outputs"] as RunTab[]).map((t) => (
                      <button
                        key={t}
                        type="button"
                        onClick={() => setRunTab(t)}
                        className={`border-b-2 px-1 py-3 text-sm font-semibold capitalize ${
                          runTab === t
                            ? "border-slate-900 text-slate-900"
                            : "border-transparent text-slate-500"
                        }`}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                  <div className="p-4">
                    {runTab === "inputs" ? (
                      <pre className="overflow-auto rounded-[8px] bg-slate-50 p-3 text-xs">
                        {JSON.stringify(activeRun.input_json, null, 2)}
                      </pre>
                    ) : null}
                    {runTab === "activity" ? (
                      <ul className="space-y-3">
                        {activity.map((step) => (
                          <li key={step.id} className="flex gap-3">
                            <span className="mt-0.5 text-[#ff7a59]">
                              {step.kind === "crm_read" ? (
                                <Table2 className="h-4 w-4" />
                              ) : (
                                <Sparkles className="h-4 w-4" />
                              )}
                            </span>
                            <div>
                              <p className="text-sm font-medium text-slate-900">
                                {step.label}
                              </p>
                              {step.detail ? (
                                <p className="text-xs text-slate-500">{step.detail}</p>
                              ) : null}
                              {step.duration_ms ? (
                                <p className="text-[11px] text-slate-400">
                                  {(step.duration_ms / 1000).toFixed(0)} sec
                                </p>
                              ) : null}
                            </div>
                          </li>
                        ))}
                        {!activity.length ? (
                          <li className="text-sm text-slate-400">
                            No activity steps recorded.
                          </li>
                        ) : null}
                      </ul>
                    ) : null}
                    {runTab === "outputs" ? (
                      <div className="space-y-2">
                        {outputs.map((o, i) => (
                          <div
                            key={i}
                            className="rounded-[8px] border border-slate-200 px-3 py-2 text-sm"
                          >
                            <p className="font-semibold text-slate-900">
                              {String((o as { field?: string }).field || "field")}
                            </p>
                            <p className="text-slate-600">
                              Proposed:{" "}
                              {String(
                                (o as { proposed?: string }).proposed || "—",
                              )}
                            </p>
                            <p className="text-xs text-emerald-700">
                              {String(
                                (o as { status?: string }).status || "proposed",
                              )}{" "}
                              · not written (simulated)
                            </p>
                          </div>
                        ))}
                        {!outputs.length ? (
                          <p className="text-sm text-slate-400">No outputs.</p>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </div>
      <BuilderSlidePanels
        panel={builderPanel}
        onClose={() => setBuilderPanel(null)}
        plan={plan}
        onPlanChange={setPlan}
      />

      <Sheet open={versionOpen} onOpenChange={(next) => !next && setVersionOpen(false)}>
        <SheetContent side="right" className="max-w-md">
          <SheetHeader>
            <SheetTitle>Version history</SheetTitle>
          </SheetHeader>
          <SheetBody className="p-4">
            <ul className="space-y-2">
              {versions.map((v) => (
                <li
                  key={v.id}
                  className="rounded-[8px] border border-slate-200 px-3 py-2 text-sm"
                >
                  <p className="font-semibold text-slate-900">
                    v{v.version_number}
                    {v.status ? ` · ${v.status}` : ""}
                  </p>
                  <p className="text-xs text-slate-500">
                    {v.change_note || "—"}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {v.created_at
                      ? new Date(v.created_at).toLocaleString()
                      : ""}
                  </p>
                </li>
              ))}
              {!versions.length ? (
                <li className="text-sm text-slate-500">No saved versions yet.</li>
              ) : null}
            </ul>
          </SheetBody>
          <div className="space-y-2 border-t border-slate-200 p-4">
            <input
              value={versionNote}
              onChange={(e) => setVersionNote(e.target.value)}
              placeholder="Note for saved version"
              className="h-9 w-full rounded-[6px] border border-slate-200 px-2 text-sm"
            />
            <button
              type="button"
              disabled={versionBusy}
              onClick={() => void onSaveVersion()}
              className="h-9 w-full rounded-[6px] bg-[#2e475d] text-sm font-bold text-white disabled:opacity-50"
            >
              Save version
            </button>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}

export default function HubAgentEditorPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-500">Loading agent…</div>}>
      <HubAgentEditorInner />
    </Suspense>
  );
}
