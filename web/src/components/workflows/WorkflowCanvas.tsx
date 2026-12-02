"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useState,
  type ForwardedRef,
} from "react";
import {
  Background,
  BackgroundVariant,
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
  type OnSelectionChangeParams,
  type Viewport,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Crosshair,
  Hand,
  HelpCircle,
  Layers,
  Minus,
  MousePointer2,
  Plus,
  Settings2,
} from "lucide-react";
import { AddableEdge } from "./AddableEdge";
import { FlowNode } from "./FlowNode";
import {
  ACTION_CATALOG,
  type FlowNodeData,
  kindForAction,
  labelForAction,
  labelForTrigger,
} from "./flowModel";
import type { WorkflowGraphEdge, WorkflowGraphNode } from "@/lib/api/workflows";

const nodeTypes = { flowNode: FlowNode };
const edgeTypes = { addable: AddableEdge };

export type WorkflowCanvasHandle = {
  addStep: (actionType: string, opts?: { afterId?: string; edgeId?: string }) => void;
  setTrigger: (triggerType: string) => void;
  updateSelected: (data: FlowNodeData) => void;
  deleteSelected: () => void;
  undo: () => void;
  redo: () => void;
  getGraph: () => {
    nodes: WorkflowGraphNode[];
    edges: WorkflowGraphEdge[];
  };
  getSelectedData: () => FlowNodeData | null;
  canUndo: () => boolean;
  canRedo: () => boolean;
};

type Props = {
  initialNodes: WorkflowGraphNode[];
  initialEdges: WorkflowGraphEdge[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onDirty?: () => void;
  onViewportChange?: (viewport: Viewport) => void;
  onRequestAddAction?: (ctx: { edgeId?: string; afterId?: string }) => void;
  onRequestChooseTrigger?: (nodeId: string) => void;
};

type Snapshot = { nodes: Node[]; edges: Edge[] };

function toRfNodes(nodes: WorkflowGraphNode[]): Node[] {
  return nodes.map((n) => ({
    id: n.id,
    type: n.type || "flowNode",
    position: n.position,
    data: n.data || {},
  }));
}

function toRfEdges(edges: WorkflowGraphEdge[]): Edge[] {
  return edges.map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    sourceHandle: e.sourceHandle ?? undefined,
    targetHandle: e.targetHandle ?? undefined,
    label: e.label,
    type: "addable",
  }));
}

function fromRf(
  nodes: Node[],
  edges: Edge[],
): { nodes: WorkflowGraphNode[]; edges: WorkflowGraphEdge[] } {
  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.type || "flowNode",
      position: n.position,
      data: (n.data || {}) as Record<string, unknown>,
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle,
      targetHandle: e.targetHandle,
      label: typeof e.label === "string" ? e.label : undefined,
      type: "addable",
    })),
  };
}

function makeActionNode(actionType: string, position: { x: number; y: number }): Node {
  const cat = ACTION_CATALOG.find((a) => a.type === actionType);
  const id = `step-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
  return {
    id,
    type: "flowNode",
    position,
    data: {
      kind: cat?.kind || kindForAction(actionType),
      label: cat?.label || labelForAction(actionType),
      subtitle:
        actionType === "delay"
          ? `${cat?.defaultParams?.amount || 1} ${cat?.defaultParams?.unit || "days"}`
          : actionType,
      actionType,
      params: { ...(cat?.defaultParams || {}) },
    } satisfies FlowNodeData,
  };
}

function CanvasInner(
  {
    initialNodes,
    initialEdges,
    selectedId,
    onSelect,
    onDirty,
    onViewportChange,
    onRequestAddAction,
    onRequestChooseTrigger,
  }: Props,
  ref: ForwardedRef<WorkflowCanvasHandle>,
) {
  const [nodes, setNodes, onNodesChange] = useNodesState(toRfNodes(initialNodes));
  const [edges, setEdges, onEdgesChange] = useEdgesState(toRfEdges(initialEdges));
  const [interaction, setInteraction] = useState<"select" | "pan">("select");
  const [zoomPct, setZoomPct] = useState(100);
  const { fitView, zoomIn, zoomOut, getZoom, setViewport, getViewport } =
    useReactFlow();

  const [past, setPast] = useState<Snapshot[]>([]);
  const [future, setFuture] = useState<Snapshot[]>([]);

  const pushHistory = useCallback(
    (nextNodes: Node[], nextEdges: Edge[]) => {
      setPast((p) => [...p.slice(-39), { nodes, edges }]);
      setFuture([]);
      setNodes(nextNodes);
      setEdges(nextEdges);
      onDirty?.();
    },
    [edges, nodes, onDirty, setEdges, setNodes],
  );

  const selectedData = useMemo(() => {
    const n = nodes.find((x) => x.id === selectedId);
    return (n?.data || null) as FlowNodeData | null;
  }, [nodes, selectedId]);

  useEffect(() => {
    const onChoose = (ev: Event) => {
      const detail = (ev as CustomEvent<{ nodeId: string }>).detail;
      onRequestChooseTrigger?.(detail.nodeId);
    };
    const onInsert = (ev: Event) => {
      const detail = (ev as CustomEvent<{ edgeId?: string; afterId?: string }>)
        .detail;
      onRequestAddAction?.({
        edgeId: detail.edgeId || undefined,
        afterId: detail.afterId,
      });
    };
    window.addEventListener("bv-flow-choose-trigger", onChoose);
    window.addEventListener("bv-flow-insert-on-edge", onInsert);
    return () => {
      window.removeEventListener("bv-flow-choose-trigger", onChoose);
      window.removeEventListener("bv-flow-insert-on-edge", onInsert);
    };
  }, [onRequestAddAction, onRequestChooseTrigger]);

  const onConnect = useCallback(
    (connection: Connection) => {
      const next = addEdge(
        {
          ...connection,
          id: `e-${connection.source}-${connection.target}-${connection.sourceHandle || "out"}`,
          type: "addable",
        },
        edges,
      );
      pushHistory(nodes, next);
    },
    [edges, nodes, pushHistory],
  );

  const onSelectionChange = useCallback(
    ({ nodes: sel }: OnSelectionChangeParams) => {
      onSelect(sel[0]?.id ?? null);
    },
    [onSelect],
  );

  useImperativeHandle(
    ref,
    () => ({
      addStep(actionType: string, opts) {
        if (opts?.edgeId) {
          const edge = edges.find((e) => e.id === opts.edgeId);
          if (!edge) return;
          const sourceNode = nodes.find((n) => n.id === edge.source);
          const targetNode = nodes.find((n) => n.id === edge.target);
          const midY =
            ((sourceNode?.position.y ?? 0) + (targetNode?.position.y ?? 200)) / 2;
          const midX = sourceNode?.position.x ?? 320;
          const node = makeActionNode(actionType, { x: midX, y: midY + 20 });
          const nextNodes = [...nodes, node];
          const nextEdges = edges
            .filter((e) => e.id !== edge.id)
            .concat([
              {
                id: `e-${edge.source}-${node.id}`,
                source: edge.source,
                target: node.id,
                sourceHandle: edge.sourceHandle,
                type: "addable",
              },
              {
                id: `e-${node.id}-${edge.target}`,
                source: node.id,
                target: edge.target,
                type: "addable",
              },
            ]);
          // Shift descendants down a bit for clarity
          const shifted = nextNodes.map((n) =>
            n.position.y > midY && n.id !== node.id
              ? { ...n, position: { ...n.position, y: n.position.y + 140 } }
              : n,
          );
          pushHistory(shifted, nextEdges);
          onSelect(node.id);
          return;
        }

        const afterId =
          opts?.afterId ||
          selectedId ||
          nodes.find((n) => n.id === "trigger")?.id ||
          nodes[nodes.length - 1]?.id;
        const after = nodes.find((n) => n.id === afterId);
        const y = (after?.position.y ?? 80) + 160;
        const x = after?.position.x ?? 320;
        const node = makeActionNode(actionType, { x, y });

        // If after has an outgoing edge, insert between; else append
        const out = edges.find((e) => e.source === afterId && !e.sourceHandle);
        if (out && afterId) {
          const targetY =
            nodes.find((t) => t.id === out.target)?.position.y ?? y;
          const placed = [...nodes, node].map((n) => {
            if (n.id === node.id) return { ...n, position: { x, y } };
            if (n.position.y >= targetY) {
              return { ...n, position: { ...n.position, y: n.position.y + 140 } };
            }
            return n;
          });
          const nextEdges = edges
            .filter((e) => e.id !== out.id)
            .concat([
              {
                id: `e-${afterId}-${node.id}`,
                source: afterId,
                target: node.id,
                type: "addable",
              },
              {
                id: `e-${node.id}-${out.target}`,
                source: node.id,
                target: out.target,
                type: "addable",
              },
            ]);
          pushHistory(placed, nextEdges);
          onSelect(node.id);
          return;
        }

        const nextNodes = [...nodes, node];
        const nextEdges = afterId
          ? [
              ...edges,
              {
                id: `e-${afterId}-${node.id}`,
                source: afterId,
                target: node.id,
                type: "addable",
              },
            ]
          : edges;
        pushHistory(nextNodes, nextEdges);
        onSelect(node.id);
      },
      setTrigger(triggerType: string) {
        const next = nodes.map((n) =>
          n.id === "trigger"
            ? {
                ...n,
                data: {
                  kind: "trigger",
                  label: "Trigger",
                  subtitle: labelForTrigger(triggerType),
                  triggerType,
                  triggerConfigured: true,
                } satisfies FlowNodeData,
              }
            : n,
        );
        pushHistory(next, edges);
        onSelect("trigger");
      },
      updateSelected(data: FlowNodeData) {
        if (!selectedId) return;
        const next = nodes.map((n) =>
          n.id === selectedId ? { ...n, data } : n,
        );
        pushHistory(next, edges);
      },
      deleteSelected() {
        if (!selectedId || selectedId === "trigger") return;
        const nextNodes = nodes.filter((n) => n.id !== selectedId);
        // reconnect around deleted node
        const incoming = edges.filter((e) => e.target === selectedId);
        const outgoing = edges.filter((e) => e.source === selectedId);
        let nextEdges = edges.filter(
          (e) => e.source !== selectedId && e.target !== selectedId,
        );
        for (const inn of incoming) {
          for (const out of outgoing) {
            nextEdges = nextEdges.concat({
              id: `e-${inn.source}-${out.target}-${Date.now()}`,
              source: inn.source,
              target: out.target,
              sourceHandle: inn.sourceHandle,
              type: "addable",
            });
          }
        }
        pushHistory(nextNodes, nextEdges);
        onSelect(null);
      },
      undo() {
        if (!past.length) return;
        const prev = past[past.length - 1];
        setPast((p) => p.slice(0, -1));
        setFuture((f) => [{ nodes, edges }, ...f].slice(0, 40));
        setNodes(prev.nodes);
        setEdges(prev.edges);
        onDirty?.();
      },
      redo() {
        if (!future.length) return;
        const next = future[0];
        setFuture((f) => f.slice(1));
        setPast((p) => [...p, { nodes, edges }].slice(-40));
        setNodes(next.nodes);
        setEdges(next.edges);
        onDirty?.();
      },
      getGraph() {
        return fromRf(nodes, edges);
      },
      getSelectedData() {
        return selectedData;
      },
      canUndo() {
        return past.length > 0;
      },
      canRedo() {
        return future.length > 0;
      },
    }),
    [
      edges,
      future,
      nodes,
      onDirty,
      onSelect,
      past,
      pushHistory,
      selectedData,
      selectedId,
      setEdges,
      setNodes,
    ],
  );

  return (
    <div className="relative h-full w-full">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        nodesDraggable={interaction === "select"}
        panOnDrag={interaction === "pan" || undefined}
        selectionOnDrag={interaction === "select"}
        onNodesChange={(changes) => {
          onNodesChange(changes);
          if (
            changes.some(
              (c) => c.type === "position" && "dragging" in c && !c.dragging,
            )
          ) {
            onDirty?.();
          }
        }}
        onEdgesChange={(changes) => {
          onEdgesChange(changes);
          onDirty?.();
        }}
        onConnect={onConnect}
        onSelectionChange={onSelectionChange}
        onMoveEnd={(_, viewport) => {
          setZoomPct(Math.round(viewport.zoom * 100));
          onViewportChange?.(viewport);
        }}
        fitView
        fitViewOptions={{ padding: 0.35 }}
        minZoom={0.35}
        maxZoom={1.75}
        proOptions={{ hideAttribution: true }}
        defaultEdgeOptions={{ type: "addable" }}
        className="bg-[#f5f8fa]"
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={16}
          size={1.1}
          color="#c5d0dc"
        />
      </ReactFlow>

      {/* Floating HubSpot-style controls */}
      <div className="pointer-events-none absolute inset-x-0 bottom-4 z-10 flex items-end justify-between px-4">
        <div className="pointer-events-auto flex items-center gap-1 rounded-full border border-slate-200 bg-white p-1 shadow-md">
          <button
            type="button"
            title="Select"
            onClick={() => setInteraction("select")}
            className={`flex h-8 w-8 items-center justify-center rounded-full ${
              interaction === "select"
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <MousePointer2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            title="Pan"
            onClick={() => setInteraction("pan")}
            className={`flex h-8 w-8 items-center justify-center rounded-full ${
              interaction === "pan"
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <Hand className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            title="Center"
            onClick={() => fitView({ padding: 0.35, duration: 200 })}
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <Crosshair className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="pointer-events-auto flex items-center gap-1 rounded-full border border-slate-200 bg-white p-1 shadow-md">
          <button
            type="button"
            title="Zoom out"
            onClick={() => {
              zoomOut({ duration: 120 });
              setZoomPct(Math.round(getZoom() * 100));
            }}
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            className="min-w-[3.25rem] px-1 text-center text-xs font-semibold text-slate-700"
            onClick={() => {
              const vp = getViewport();
              setViewport({ ...vp, zoom: 1 }, { duration: 120 });
              setZoomPct(100);
            }}
          >
            {zoomPct}%
          </button>
          <button
            type="button"
            title="Zoom in"
            onClick={() => {
              zoomIn({ duration: 120 });
              setZoomPct(Math.round(getZoom() * 100));
            }}
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="pointer-events-auto flex items-center gap-1 rounded-full border border-slate-200 bg-white p-1 shadow-md">
          <button
            type="button"
            title="View settings"
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <Settings2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            title="Layers"
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <Layers className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            title="Help"
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100"
          >
            <HelpCircle className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}

const CanvasForward = forwardRef(CanvasInner);

export const WorkflowCanvas = forwardRef<WorkflowCanvasHandle, Props>(
  function WorkflowCanvas(props, ref) {
    return (
      <ReactFlowProvider>
        <CanvasForward {...props} ref={ref} />
      </ReactFlowProvider>
    );
  },
);
