"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  Check,
  History,
  Pencil,
  Plus,
  Redo2,
  Undo2,
  X,
} from "lucide-react";
import type { Viewport } from "@xyflow/react";
import { ActionPicker } from "@/components/workflows/ActionPicker";
import { FlowAssistant } from "@/components/workflows/FlowAssistant";
import { NodeConfigPanel } from "@/components/workflows/NodeConfigPanel";
import { TriggerPicker } from "@/components/workflows/TriggerPicker";
import {
  WorkflowCanvas,
  type WorkflowCanvasHandle,
} from "@/components/workflows/WorkflowCanvas";
import {
  definitionFromGraph,
  graphFromDefinition,
  labelForAction,
  labelForTrigger,
  type FlowNodeData,
} from "@/components/workflows/flowModel";
import { ApiError } from "@/lib/api/client";
import {
  getWorkflow,
  getWorkflowMeta,
  listWorkflowRuns,
  listWorkflowVersions,
  publishWorkflow,
  runWorkflow,
  saveWorkflowVersion,
  updateWorkflow,
  type WorkflowItem,
  type WorkflowRun,
  type WorkflowVersion,
} from "@/lib/api/workflows";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type Mode = "edit" | "history";

function WorkflowEditorInner() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const search = useSearchParams();
  const { ready, tenantId } = useAuth();
  const canvasRef = useRef<WorkflowCanvasHandle>(null);

  const [mounted, setMounted] = useState(false);
  useEffect(() => {
    setMounted(true);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  const [workflow, setWorkflow] = useState<WorkflowItem | null>(null);
  const [version, setVersion] = useState<WorkflowVersion | null>(null);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>("trigger");
  const [selectedData, setSelectedData] = useState<FlowNodeData | null>(null);
  const [name, setName] = useState("");
  const [editingName, setEditingName] = useState(false);
  const [triggerType, setTriggerType] = useState("manual");
  const [triggerConfigured, setTriggerConfigured] = useState(false);
  const [graphKey, setGraphKey] = useState(0);
  const [initialGraph, setInitialGraph] = useState(() =>
    graphFromDefinition("manual", null),
  );
  const [viewport, setViewport] = useState<Viewport | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("edit");
  const [showTriggerPicker, setShowTriggerPicker] = useState(false);
  const [showActionPicker, setShowActionPicker] = useState(false);
  const [insertCtx, setInsertCtx] = useState<{
    edgeId?: string;
    afterId?: string;
  } | null>(null);
  const [actionSummary, setActionSummary] = useState<string[]>([]);
  const [historyTick, setHistoryTick] = useState(0);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [wf, versions, , runBody] = await Promise.all([
        getWorkflow(id),
        listWorkflowVersions(id),
        getWorkflowMeta().catch(() => ({ trigger_types: [], action_types: [] })),
        listWorkflowRuns(id).catch(() => ({ items: [] as WorkflowRun[] })),
      ]);
      setWorkflow(wf);
      setName(wf.name);
      setTriggerType(wf.trigger_type);
      setRuns(runBody.items || []);
      const latest = versions.items?.[0] || null;
      setVersion(latest);
      const g = graphFromDefinition(wf.trigger_type, latest?.definition);
      const triggerData = (g.nodes.find((n) => n.id === "trigger")?.data ||
        {}) as FlowNodeData;
      const hasRealActions = Boolean(
        latest?.definition?.actions?.some(
          (a) =>
            !(
              a.type === "log" &&
              String((a.params as { message?: string } | undefined)?.message) ===
                "empty flow"
            ),
        ),
      );
      const configured =
        triggerData.triggerConfigured === true ||
        (triggerData.triggerConfigured == null && hasRealActions);
      const nodes = g.nodes.map((n) =>
        n.id === "trigger"
          ? {
              ...n,
              data: {
                kind: "trigger",
                label: "Trigger",
                subtitle: configured
                  ? labelForTrigger(wf.trigger_type)
                  : undefined,
                triggerType: wf.trigger_type,
                triggerConfigured: configured,
              } satisfies FlowNodeData,
            }
          : n,
      );
      setTriggerConfigured(configured);
      setInitialGraph({ nodes, edges: g.edges });
      setActionSummary(
        nodes
          .filter((n) => n.id !== "trigger")
          .map((n) => {
            const d = (n.data || {}) as FlowNodeData;
            return d.label || labelForAction(d.actionType || "");
          }),
      );
      setGraphKey((k) => k + 1);
      setDirty(false);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load workflow"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (search.get("hint") === "agentic_step") {
      setShowActionPicker(true);
    }
  }, [search]);

  const actionPickerQuery =
    search.get("hint") === "agentic_step" ? "agent" : undefined;

  useEffect(() => {
    const t = window.setInterval(() => {
      const data = canvasRef.current?.getSelectedData() ?? null;
      setSelectedData(data);
      if (data?.kind === "trigger") {
        if (data.triggerType) setTriggerType(data.triggerType);
        setTriggerConfigured(Boolean(data.triggerConfigured));
      }
      const graph = canvasRef.current?.getGraph();
      if (graph) {
        setActionSummary(
          graph.nodes
            .filter((n) => n.id !== "trigger")
            .map((n) => {
              const d = (n.data || {}) as FlowNodeData;
              return d.label || labelForAction(d.actionType || "");
            }),
        );
      }
      setHistoryTick((x) => x + 1);
    }, 400);
    return () => window.clearInterval(t);
  }, []);

  const canUndo = useMemo(
    () => canvasRef.current?.canUndo() ?? false,
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [historyTick],
  );
  const canRedo = useMemo(
    () => canvasRef.current?.canRedo() ?? false,
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [historyTick],
  );

  async function onSave(andPublish = false) {
    if (!workflow || !canvasRef.current) return;
    setBusy(true);
    setNotice(null);
    try {
      const graph = canvasRef.current.getGraph();
      const triggerNode = graph.nodes.find((n) => n.id === "trigger");
      const tdata = triggerNode?.data as FlowNodeData | undefined;
      const nextTrigger =
        String(tdata?.triggerType || triggerType) || workflow.trigger_type;
      const patch: { name?: string; trigger_type?: string } = {};
      if (name.trim() && name.trim() !== workflow.name) {
        patch.name = name.trim();
      }
      if (nextTrigger !== workflow.trigger_type) {
        patch.trigger_type = nextTrigger;
      }
      if (Object.keys(patch).length) {
        await updateWorkflow(workflow.id, patch);
      }
      const definition = definitionFromGraph(
        nextTrigger,
        graph.nodes,
        graph.edges,
        viewport,
      );
      const saved = await saveWorkflowVersion(workflow.id, definition);
      setVersion(saved);
      if (andPublish) {
        const pub = await publishWorkflow(workflow.id, saved.id);
        setWorkflow(pub);
        setNotice("Workflow published");
      } else {
        setNotice("Draft saved");
      }
      setDirty(false);
      await load();
    } catch (err) {
      setError(errMessage(err, "Save failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onRunDraft() {
    if (!workflow) return;
    setBusy(true);
    try {
      if (dirty) await onSave(false);
      if (workflow.status !== "active") {
        await publishWorkflow(workflow.id);
      }
      await runWorkflow(workflow.id, { source: "flow-editor-test" });
      const body = await listWorkflowRuns(workflow.id);
      setRuns(body.items || []);
      setMode("history");
      setNotice("Draft run completed");
      await load();
    } catch (err) {
      setError(errMessage(err, "Run failed — publish a version first"));
    } finally {
      setBusy(false);
    }
  }

  function openActionPicker(ctx?: { edgeId?: string; afterId?: string }) {
    setInsertCtx(ctx || null);
    setShowActionPicker(true);
  }

  function applyAction(actionType: string) {
    canvasRef.current?.addStep(actionType, {
      edgeId: insertCtx?.edgeId,
      afterId: insertCtx?.afterId,
    });
    setInsertCtx(null);
    setDirty(true);
  }

  if (!mounted) {
    return (
      <div className="flex h-[70vh] items-center justify-center text-sm text-slate-500">
        Loading…
      </div>
    );
  }

  if (!ready) {
    return createPortal(
      <div className="fixed inset-0 z-[200] flex items-center justify-center bg-white text-sm text-slate-500">
        Loading…
      </div>,
      document.body,
    );
  }

  return createPortal(
    <div className="fixed inset-0 z-[200] flex flex-col overflow-hidden bg-white">
      {/* Dark HubSpot-style header */}
      <header className="flex h-12 shrink-0 items-center gap-3 bg-[#2d3e50] px-3 text-white">
        <button
          type="button"
          onClick={() => router.push("/app/workflows")}
          className="inline-flex h-8 items-center gap-1.5 rounded-[4px] px-2 text-sm text-white/80 hover:bg-white/10 hover:text-white"
        >
          <X className="h-4 w-4" />
          Exit
        </button>
        <div className="h-5 w-px bg-white/20" />
        <div className="flex min-w-0 items-center gap-1.5">
          {editingName ? (
            <input
              autoFocus
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setDirty(true);
              }}
              onBlur={() => setEditingName(false)}
              onKeyDown={(e) => {
                if (e.key === "Enter") setEditingName(false);
              }}
              className="h-8 min-w-[160px] rounded-[4px] border border-white/30 bg-white/10 px-2 text-sm font-semibold text-white outline-none"
            />
          ) : (
            <button
              type="button"
              onClick={() => setEditingName(true)}
              className="inline-flex max-w-[240px] items-center gap-1.5 truncate text-sm font-semibold"
              title={name}
            >
              <span className="truncate">{name || "Unnamed workflow"}</span>
              <Pencil className="h-3.5 w-3.5 shrink-0 text-white/60" />
            </button>
          )}
        </div>

        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={() => setMode("edit")}
            className={`h-8 rounded-[4px] px-3 text-xs font-semibold ${
              mode === "edit"
                ? "bg-white/15 text-white"
                : "text-white/70 hover:bg-white/10 hover:text-white"
            }`}
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("history");
              void listWorkflowRuns(id).then((b) => setRuns(b.items || []));
            }}
            className={`inline-flex h-8 items-center gap-1.5 rounded-[4px] px-3 text-xs font-semibold ${
              mode === "history"
                ? "bg-white/15 text-white"
                : "text-white/70 hover:bg-white/10 hover:text-white"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            Run History
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onRunDraft()}
            className="ml-1 h-8 rounded-[4px] border border-white/25 px-3 text-xs font-semibold text-white hover:bg-white/10 disabled:opacity-50"
          >
            Run current draft
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onSave(true)}
            className="ml-1 h-8 rounded-[4px] bg-[#ff7a59] px-3.5 text-xs font-bold text-white hover:bg-[#ff8f73] disabled:opacity-50"
          >
            Publish
          </button>
        </div>
      </header>

      {/* Secondary toolbar */}
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-3">
        <button
          type="button"
          title="Add action"
          onClick={() => openActionPicker({ afterId: selectedId || "trigger" })}
          className="flex h-8 w-8 items-center justify-center rounded-[6px] border border-slate-200 text-slate-700 hover:bg-slate-50"
        >
          <Plus className="h-4 w-4" />
        </button>
        <div className="h-5 w-px bg-slate-200" />
        <button
          type="button"
          title="Undo"
          disabled={!canUndo}
          onClick={() => {
            canvasRef.current?.undo();
            setDirty(true);
            setHistoryTick((x) => x + 1);
          }}
          className="flex h-8 w-8 items-center justify-center rounded-[6px] text-slate-600 hover:bg-slate-50 disabled:opacity-30"
        >
          <Undo2 className="h-4 w-4" />
        </button>
        <button
          type="button"
          title="Redo"
          disabled={!canRedo}
          onClick={() => {
            canvasRef.current?.redo();
            setDirty(true);
            setHistoryTick((x) => x + 1);
          }}
          className="flex h-8 w-8 items-center justify-center rounded-[6px] text-slate-600 hover:bg-slate-50 disabled:opacity-30"
        >
          <Redo2 className="h-4 w-4" />
        </button>
        <button
          type="button"
          disabled={busy || !dirty}
          onClick={() => void onSave(false)}
          className="ml-1 h-8 rounded-[6px] border border-slate-200 px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
        >
          Save draft
        </button>
        <div className="ml-auto flex items-center gap-1.5 text-xs text-slate-500">
          {dirty ? (
            <span className="font-medium text-amber-600">Unsaved changes</span>
          ) : (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-600" />
              <span>Saved</span>
            </>
          )}
          {version ? (
            <span className="text-slate-400">· v{version.version}</span>
          ) : null}
        </div>
      </div>

      {error ? (
        <p className="border-b border-orange-100 bg-orange-50 px-4 py-2 text-sm text-orange-700">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="border-b border-slate-100 bg-slate-50 px-4 py-2 text-sm text-slate-700">
          {notice}
        </p>
      ) : null}

      <div className="relative flex min-h-0 flex-1">
        <FlowAssistant
          workflowName={name}
          triggerType={triggerType}
          triggerConfigured={triggerConfigured}
          actionSummary={actionSummary}
          seedMessage={
            search.get("generated") === "1"
              ? "Draft from your prompt — review the trigger and actions on the canvas, then publish when ready."
              : undefined
          }
          onAddAction={(type) => {
            canvasRef.current?.addStep(type, {
              afterId: selectedId || "trigger",
            });
            setDirty(true);
          }}
          onChooseTrigger={() => setShowTriggerPicker(true)}
        />

        <div className="relative min-w-0 flex-1">
          {workflow ? (
            <WorkflowCanvas
              key={graphKey}
              ref={canvasRef}
              initialNodes={initialGraph.nodes}
              initialEdges={initialGraph.edges}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onDirty={() => setDirty(true)}
              onViewportChange={setViewport}
              onRequestAddAction={(ctx) => openActionPicker(ctx)}
              onRequestChooseTrigger={() => setShowTriggerPicker(true)}
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              Loading flow…
            </div>
          )}

          <TriggerPicker
            open={showTriggerPicker}
            current={triggerType}
            onClose={() => setShowTriggerPicker(false)}
            onPick={(type) => {
              canvasRef.current?.setTrigger(type);
              setTriggerType(type);
              setTriggerConfigured(true);
              setDirty(true);
            }}
          />
          <ActionPicker
            open={showActionPicker}
            initialQuery={actionPickerQuery}
            onClose={() => {
              setShowActionPicker(false);
              setInsertCtx(null);
            }}
            onPick={applyAction}
          />
        </div>

        {/* Right rail: config or run history */}
        <div className="flex w-[300px] shrink-0 flex-col border-l border-slate-200 bg-white">
          {mode === "history" ? (
            <div className="flex h-full flex-col">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                <p className="text-sm font-semibold text-slate-900">Run History</p>
                <button
                  type="button"
                  className="text-xs font-medium text-emerald-600"
                  onClick={() => setMode("edit")}
                >
                  Back to edit
                </button>
              </div>
              <ul className="flex-1 overflow-y-auto p-3">
                {runs.map((r) => (
                  <li
                    key={r.id}
                    className="mb-2 rounded-[8px] border border-slate-200 px-3 py-2 text-xs"
                  >
                    <p className="font-semibold text-slate-900">
                      {r.status} · {r.trigger_type}
                    </p>
                    <p className="text-slate-500">
                      {r.started_at
                        ? new Date(r.started_at).toLocaleString()
                        : ""}
                    </p>
                    {r.error ? (
                      <p className="mt-1 text-orange-600">{r.error}</p>
                    ) : null}
                  </li>
                ))}
                {!runs.length ? (
                  <li className="py-10 text-center text-sm text-slate-400">
                    No runs yet.
                  </li>
                ) : null}
              </ul>
            </div>
          ) : (
            <NodeConfigPanel
              data={selectedData}
              triggerTypes={[]}
              onChange={(next) => {
                canvasRef.current?.updateSelected(next);
                setSelectedData(next);
                if (next.kind === "trigger" && next.triggerType) {
                  setTriggerType(next.triggerType);
                  setTriggerConfigured(Boolean(next.triggerConfigured));
                }
                setDirty(true);
              }}
              onDelete={
                selectedId && selectedId !== "trigger"
                  ? () => {
                      canvasRef.current?.deleteSelected();
                      setDirty(true);
                    }
                  : undefined
              }
            />
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

export default function WorkflowEditorPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-[70vh] items-center justify-center text-sm text-slate-500">
          Loading workflow…
        </div>
      }
    >
      <WorkflowEditorInner />
    </Suspense>
  );
}
