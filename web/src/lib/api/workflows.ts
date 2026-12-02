import { api } from "@/lib/api/client";

export type WorkflowAction = {
  type: string;
  params?: Record<string, unknown>;
};

export type WorkflowGraphNode = {
  id: string;
  type?: string;
  position: { x: number; y: number };
  data?: Record<string, unknown>;
};

export type WorkflowGraphEdge = {
  id: string;
  source: string;
  target: string;
  sourceHandle?: string | null;
  targetHandle?: string | null;
  label?: string;
  type?: string;
};

export type WorkflowDefinition = {
  actions: WorkflowAction[];
  conditions?: {
    op?: string;
    rules?: { field: string; op: string; value?: unknown }[];
  };
  graph?: {
    nodes: WorkflowGraphNode[];
    edges: WorkflowGraphEdge[];
    viewport?: { x: number; y: number; zoom: number } | null;
  };
};

export type WorkflowItem = {
  id: string;
  name: string;
  description: string | null;
  status: string;
  trigger_type: string;
  object_type?: string;
  folder_id?: string | null;
  created_in?: string | null;
  soft_deleted_at?: string | null;
  published_version_id: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type WorkflowFolder = {
  id: string;
  name: string;
  created_at: string | null;
  updated_at: string | null;
};

export type WorkflowVersion = {
  id: string;
  workflow_id: string;
  version: number;
  definition: WorkflowDefinition;
  created_at: string | null;
};

export type WorkflowRun = {
  id: string;
  workflow_id: string;
  workflow_version_id: string;
  trigger_type: string;
  status: string;
  trigger_payload: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
};

export type WorkflowMeta = {
  trigger_types: string[];
  action_types: string[];
};

export type WorkflowListParams = {
  status?: string;
  view?: "all" | "needs_review" | "unused" | "deleted";
  q?: string;
  on_or_off?: "on" | "off" | "all";
  object_type?: string;
  folder_id?: string;
  created_in?: string;
  action_type?: string;
};

export function listWorkflows(statusOrParams?: string | WorkflowListParams) {
  const params =
    typeof statusOrParams === "string"
      ? { status: statusOrParams }
      : statusOrParams || {};
  const qs = new URLSearchParams();
  if (params.status) qs.set("status", params.status);
  if (params.view) qs.set("view", params.view);
  if (params.q) qs.set("q", params.q);
  if (params.on_or_off && params.on_or_off !== "all") {
    qs.set("on_or_off", params.on_or_off);
  }
  if (params.object_type) qs.set("object_type", params.object_type);
  if (params.folder_id) qs.set("folder_id", params.folder_id);
  if (params.created_in) qs.set("created_in", params.created_in);
  if (params.action_type) qs.set("action_type", params.action_type);
  const query = qs.toString();
  return api.get<{
    items: WorkflowItem[];
    counts?: {
      all: number;
      needs_review: number;
      unused: number;
      deleted: number;
    };
  }>(`/v1/workflows${query ? `?${query}` : ""}`);
}

export function getWorkflow(id: string) {
  return api.get<WorkflowItem>(`/v1/workflows/${encodeURIComponent(id)}`);
}

export function getWorkflowMeta() {
  return api.get<WorkflowMeta>("/v1/workflows/meta");
}

export function createWorkflow(body: {
  name: string;
  description?: string;
  trigger_type: string;
  definition?: WorkflowDefinition;
  created_in?: string;
  folder_id?: string;
}) {
  return api.post<{ workflow: WorkflowItem; version: WorkflowVersion }>(
    "/v1/workflows",
    body,
  );
}

export function updateWorkflow(
  id: string,
  body: Partial<{
    name: string;
    description: string | null;
    status: string;
    trigger_type: string;
    folder_id: string | null;
    created_in: string;
  }>,
) {
  return api.patch<WorkflowItem>(`/v1/workflows/${encodeURIComponent(id)}`, body);
}

export function cloneWorkflow(id: string, name?: string) {
  return api.post<{ workflow: WorkflowItem; version: WorkflowVersion }>(
    `/v1/workflows/${encodeURIComponent(id)}/clone`,
    name ? { name } : {},
  );
}

export function deleteWorkflow(id: string) {
  return api.delete<WorkflowItem>(`/v1/workflows/${encodeURIComponent(id)}`);
}

export function restoreWorkflow(id: string) {
  return api.post<WorkflowItem>(
    `/v1/workflows/${encodeURIComponent(id)}/restore`,
    {},
  );
}

export function listWorkflowFolders() {
  return api.get<{ items: WorkflowFolder[] }>("/v1/workflows/folders");
}

export function createWorkflowFolder(name: string) {
  return api.post<WorkflowFolder>("/v1/workflows/folders", { name });
}

export function saveWorkflowVersion(id: string, definition: WorkflowDefinition) {
  return api.post<WorkflowVersion>(
    `/v1/workflows/${encodeURIComponent(id)}/versions`,
    { definition },
  );
}

export function listWorkflowVersions(id: string) {
  return api.get<{ items: WorkflowVersion[] }>(
    `/v1/workflows/${encodeURIComponent(id)}/versions`,
  );
}

export function publishWorkflow(id: string, versionId?: string) {
  const qs = versionId ? `?version_id=${encodeURIComponent(versionId)}` : "";
  return api.post<WorkflowItem>(
    `/v1/workflows/${encodeURIComponent(id)}/publish${qs}`,
    {},
  );
}

export function listWorkflowRuns(id: string) {
  return api.get<{ items: WorkflowRun[] }>(
    `/v1/workflows/${encodeURIComponent(id)}/runs`,
  );
}

export function runWorkflow(id: string, payload?: Record<string, unknown>) {
  return api.post<WorkflowRun>(`/v1/workflows/${encodeURIComponent(id)}/run`, {
    payload: payload ?? {},
  });
}

export function assistWorkflow(body: {
  message: string;
  workflow_name?: string;
  trigger_type?: string;
  trigger_configured?: boolean;
  actions?: string[];
}) {
  return api.post<{
    reply: string;
    suggestions: { type: string; value: string; label: string }[];
  }>("/v1/workflows/assist", body);
}
