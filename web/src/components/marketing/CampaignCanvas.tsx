"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Mail, MessageCircle, Plus, FileText, Layout } from "lucide-react";

export type AssetNodeData = {
  label: string;
  asset_type: string;
  status?: string;
};

const ICONS: Record<string, React.ReactNode> = {
  whatsapp: <MessageCircle className="h-4 w-4 text-emerald-600" />,
  email: <Mail className="h-4 w-4 text-amber-600" />,
  landing_page: <Layout className="h-4 w-4 text-violet-600" />,
  default: <FileText className="h-4 w-4 text-text-muted" />,
};

function AssetNode({ data }: NodeProps<Node<AssetNodeData>>) {
  const d = data;
  return (
    <div className="min-w-[160px] rounded-[10px] border border-line bg-white px-3 py-2 shadow-sm">
      <Handle type="target" position={Position.Left} className="!bg-primary" />
      <div className="flex items-center gap-2">
        {ICONS[d.asset_type] || ICONS.default}
        <div>
          <p className="text-xs font-semibold text-text">{d.label}</p>
          <p className="text-[10px] capitalize text-text-soft">
            {d.asset_type.replace("_", " ")} · {d.status || "draft"}
          </p>
        </div>
      </div>
      <Handle type="source" position={Position.Right} className="!bg-primary" />
    </div>
  );
}

const nodeTypes = { asset: AssetNode };

type Props = {
  initialNodes?: Node[];
  initialEdges?: Edge[];
  onSave?: (graph: { nodes: Node[]; edges: Edge[] }) => void;
  onAddAsset?: (assetType: string, label: string) => void;
};

function CanvasInner({ initialNodes, initialEdges, onSave, onAddAsset }: Props) {
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes || []);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges || []);
  const [picker, setPicker] = useState(false);

  useEffect(() => {
    setNodes(initialNodes || []);
    setEdges(initialEdges || []);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  const onConnect = useCallback(
    (connection: Connection) => {
      setEdges((eds) => addEdge({ ...connection, id: crypto.randomUUID() }, eds));
    },
    [setEdges],
  );

  const types = useMemo(
    () => [
      { type: "whatsapp", label: "WhatsApp message" },
      { type: "email", label: "Marketing email" },
      { type: "landing_page", label: "Landing page" },
      { type: "form", label: "Form" },
      { type: "social", label: "Social post" },
      { type: "workflow", label: "Workflow / automation" },
      { type: "file", label: "File / PDF" },
    ],
    [],
  );

  function addAsset(type: string, label: string) {
    const id = crypto.randomUUID();
    const node: Node = {
      id,
      type: "asset",
      position: { x: 120 + nodes.length * 40, y: 100 + (nodes.length % 3) * 80 },
      data: { label, asset_type: type, status: "draft" },
    };
    setNodes((ns) => [...ns, node]);
    onAddAsset?.(type, label);
    setPicker(false);
  }

  return (
    <div className="relative h-[min(70vh,640px)] w-full rounded-[10px] border border-line bg-[#f5f5f5]">
      <div className="absolute left-3 top-3 z-10 flex gap-2">
        <button
          type="button"
          onClick={() => setPicker((p) => !p)}
          className="inline-flex h-9 items-center gap-1 rounded-[6px] bg-primary px-3 text-sm font-bold text-white"
        >
          <Plus className="h-4 w-4" />
          Add asset
        </button>
        <button
          type="button"
          onClick={() => onSave?.({ nodes, edges })}
          className="inline-flex h-9 items-center rounded-[6px] border border-line bg-white px-3 text-sm"
        >
          Save canvas
        </button>
      </div>
      {picker ? (
        <div className="absolute left-3 top-14 z-10 w-56 rounded-[8px] border border-line bg-white py-1 shadow-lg">
          <p className="px-3 py-1 text-[11px] uppercase text-text-soft">New</p>
          {types.map((t) => (
            <button
              key={t.type}
              type="button"
              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
              onClick={() => addAsset(t.type, t.label)}
            >
              {t.label}
            </button>
          ))}
        </div>
      ) : null}
      {!nodes.length ? (
        <button
          type="button"
          onClick={() => setPicker(true)}
          className="absolute left-1/2 top-1/2 z-[5] flex h-40 w-40 -translate-x-1/2 -translate-y-1/2 flex-col items-center justify-center rounded-[12px] border-2 border-dashed border-line bg-white/80 text-sm text-text-muted"
        >
          <Plus className="mb-2 h-6 w-6" />
          Add assets
        </button>
      ) : null}
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        nodeTypes={nodeTypes}
        fitView
      >
        <Background variant={BackgroundVariant.Dots} gap={16} size={1} />
        <Controls />
        <MiniMap />
      </ReactFlow>
    </div>
  );
}

export function CampaignCanvas(props: Props) {
  return (
    <ReactFlowProvider>
      <CanvasInner {...props} />
    </ReactFlowProvider>
  );
}
