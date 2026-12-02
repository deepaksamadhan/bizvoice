import type {
  WorkflowAction,
  WorkflowDefinition,
  WorkflowGraphEdge,
  WorkflowGraphNode,
} from "@/lib/api/workflows";

export type FlowNodeKind =
  | "trigger"
  | "action"
  | "delay"
  | "if_else"
  | "end";

export type FlowNodeData = {
  kind: FlowNodeKind;
  label: string;
  subtitle?: string;
  triggerType?: string;
  triggerConfigured?: boolean;
  actionType?: string;
  params?: Record<string, unknown>;
};

export const TRIGGER_CATALOG: { type: string; label: string; blurb: string }[] = [
  {
    type: "contact.created",
    label: "Contact is created",
    blurb: "When a new contact is added to the CRM",
  },
  {
    type: "contact.updated",
    label: "Contact is updated",
    blurb: "When contact properties change",
  },
  {
    type: "company.created",
    label: "Company is created",
    blurb: "When a new company record is created",
  },
  {
    type: "deal.created",
    label: "Deal is created",
    blurb: "When a new deal enters the pipeline",
  },
  {
    type: "deal.stage_changed",
    label: "Deal stage changes",
    blurb: "When a deal moves to another stage",
  },
  {
    type: "task.completed",
    label: "Task is completed",
    blurb: "When a CRM task is marked complete",
  },
  {
    type: "email.opened",
    label: "Email is opened",
    blurb: "When a tracked email open is recorded",
  },
  {
    type: "email.clicked",
    label: "Email link is clicked",
    blurb: "When a tracked email link is clicked",
  },
  {
    type: "ticket.created",
    label: "Ticket is created",
    blurb: "When a support ticket is opened",
  },
  {
    type: "manual",
    label: "Manual enrollment",
    blurb: "Run only when you enroll records yourself",
  },
];

export const ACTION_CATALOG: {
  type: string;
  label: string;
  kind: FlowNodeKind;
  defaultParams?: Record<string, unknown>;
}[] = [
  {
    type: "task.create",
    label: "Create task",
    kind: "action",
    defaultParams: { title: "Follow up" },
  },
  {
    type: "crm.log_activity",
    label: "Log CRM activity",
    kind: "action",
    defaultParams: { subject: "Workflow activity", activity_type: "note" },
  },
  {
    type: "email.send",
    label: "Send email",
    kind: "action",
    defaultParams: { subject: "Follow up", body: "Hello…" },
  },
  {
    type: "crm.assign_owner",
    label: "Assign owner",
    kind: "action",
    defaultParams: {},
  },
  {
    type: "crm.update_property",
    label: "Update property",
    kind: "action",
    defaultParams: {
      field: "lifecycle_status",
      value: "marketing_qualified_lead",
    },
  },
  {
    type: "notification.create",
    label: "Send notification",
    kind: "action",
    defaultParams: { message: "Workflow notification" },
  },
  {
    type: "ticket.add_note",
    label: "Add ticket note",
    kind: "action",
    defaultParams: { body: "Workflow note" },
  },
  {
    type: "log",
    label: "Log event",
    kind: "action",
    defaultParams: { message: "logged" },
  },
  {
    type: "delay",
    label: "Delay",
    kind: "delay",
    defaultParams: { amount: 1, unit: "days" },
  },
  {
    type: "branch.if_else",
    label: "If / else branch",
    kind: "if_else",
    defaultParams: {
      conditions: {
        op: "and",
        rules: [{ field: "status", op: "eq", value: "open" }],
      },
    },
  },
  { type: "end", label: "End", kind: "end", defaultParams: {} },
  {
    type: "agent.run",
    label: "Run AI agent",
    kind: "action",
    defaultParams: { prompt: "Analyze this record and suggest next steps" },
  },
  {
    type: "approval.request",
    label: "Request approval",
    kind: "action",
    defaultParams: {
      title: "Approve agent action",
      body: "Please review and approve before continuing.",
    },
  },
];

export function labelForAction(type: string): string {
  return ACTION_CATALOG.find((a) => a.type === type)?.label || type;
}

export function kindForAction(type: string): FlowNodeKind {
  return ACTION_CATALOG.find((a) => a.type === type)?.kind || "action";
}

export function labelForTrigger(type: string): string {
  return TRIGGER_CATALOG.find((t) => t.type === type)?.label || type;
}

export function buildBlankGraph(): {
  nodes: WorkflowGraphNode[];
  edges: WorkflowGraphEdge[];
} {
  return {
    nodes: [
      {
        id: "trigger",
        type: "flowNode",
        position: { x: 320, y: 80 },
        data: {
          kind: "trigger",
          label: "Trigger",
          triggerConfigured: false,
          triggerType: "manual",
        },
      },
    ],
    edges: [],
  };
}

export function buildDefaultGraph(
  triggerType: string,
  actions: WorkflowAction[],
  opts?: { configured?: boolean },
): { nodes: WorkflowGraphNode[]; edges: WorkflowGraphEdge[] } {
  const configured = opts?.configured ?? Boolean(triggerType);
  const nodes: WorkflowGraphNode[] = [
    {
      id: "trigger",
      type: "flowNode",
      position: { x: 320, y: 80 },
      data: {
        kind: "trigger",
        label: "Trigger",
        subtitle: configured ? labelForTrigger(triggerType) : undefined,
        triggerType,
        triggerConfigured: configured,
      },
    },
  ];
  const edges: WorkflowGraphEdge[] = [];
  let prev = "trigger";
  let y = 220;
  // Configured trigger with empty actions = HubSpot-like blank canvas (add via +).
  const list = actions;
  list.forEach((action, idx) => {
    const id = `action-${idx + 1}`;
    nodes.push({
      id,
      type: "flowNode",
      position: { x: 320, y },
      data: {
        kind: kindForAction(action.type),
        label: labelForAction(action.type),
        subtitle: action.type,
        actionType: action.type,
        params: action.params || {},
      },
    });
    edges.push({
      id: `e-${prev}-${id}`,
      source: prev,
      target: id,
      type: "addable",
    });
    prev = id;
    y += 140;
  });
  return { nodes, edges };
}

export function definitionFromGraph(
  triggerType: string,
  nodes: WorkflowGraphNode[],
  edges: WorkflowGraphEdge[],
  viewport?: { x: number; y: number; zoom: number } | null,
): WorkflowDefinition {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const outgoing = new Map<string, string[]>();
  for (const e of edges) {
    const list = outgoing.get(e.source) ?? [];
    list.push(e.target);
    outgoing.set(e.source, list);
  }

  const ordered: WorkflowAction[] = [];
  const seen = new Set<string>();
  const queue = ["trigger"];
  while (queue.length) {
    const id = queue.shift()!;
    for (const nid of outgoing.get(id) || []) {
      if (seen.has(nid)) continue;
      seen.add(nid);
      const node = byId.get(nid);
      const data = (node?.data || {}) as FlowNodeData;
      if (data.kind !== "trigger" && data.actionType) {
        ordered.push({
          type: data.actionType,
          params: (data.params as Record<string, unknown>) || {},
        });
      }
      queue.push(nid);
    }
  }

  // Allow trigger-only drafts (empty actions). Backend validate_definition permits this
  // when graph includes a trigger node; publish still requires a real action.
  return {
    actions: ordered,
    graph: { nodes, edges, viewport: viewport ?? null },
  };
}

export function graphFromDefinition(
  triggerType: string,
  definition: WorkflowDefinition | null | undefined,
): { nodes: WorkflowGraphNode[]; edges: WorkflowGraphEdge[] } {
  if (definition?.graph?.nodes?.length) {
    return {
      nodes: definition.graph.nodes.map((n) =>
        n.type === "flowNode" || !n.type ? { ...n, type: "flowNode" } : n,
      ),
      edges: (definition.graph.edges || []).map((e) => ({
        ...e,
        type: e.type || "addable",
      })),
    };
  }
  if (!definition?.actions?.length) {
    return buildBlankGraph();
  }
  return buildDefaultGraph(triggerType, definition.actions, { configured: true });
}
