import { api, apiBlob, ApiError } from "@/lib/api/client";

export type AgentHubMarketplaceAgent = {
  id: string;
  name: string;
  category: string;
  description: string;
  capabilities: string[];
  href: string;
  permission: string;
  enabled: boolean;
  install_status?: string;
  agent_id?: string | null;
  metric_label: string;
  active: boolean;
};

export type AgentHubOutcome = {
  id: string;
  title: string;
  goal: string;
  icon: string;
  agents: AgentHubMarketplaceAgent[];
};

export type AgentHubSuggestion = {
  id: string;
  kind: string;
  title: string;
  description: string;
  href: string;
  trigger_type?: string;
  template_id?: string;
};

export type AgentHubOverview = {
  metrics: {
    studio_agents: number;
    hub_agents?: number;
    workflows_active: number;
    workflow_runs_failed: number;
    recommended_companies: number;
    open_deals: number;
    deals_missing_amount: number;
    unowned_contacts: number;
    unowned_companies: number;
    tickets_open: number;
    knowledge_sources: number;
    campaigns: number;
    email_open_rate_pct: number;
    nurture_touchpoints: number;
    executions_total?: number;
    executions_failed?: number;
    inbox_pending?: number;
  };
  outcomes: AgentHubOutcome[];
  marketplace: AgentHubMarketplaceAgent[];
  suggestions: AgentHubSuggestion[];
  attention_count: number;
};

export type AgentPlanItem = {
  id: string;
  label: string;
  approval_required?: boolean;
};

export type AgentPlanPermissions = {
  only_admins_can_run?: boolean;
  run_limit?: number | null;
};

export type AgentPlan = {
  starting_point?: string;
  inputs?: AgentPlanItem[];
  context?: AgentPlanItem[];
  actions?: AgentPlanItem[];
  run_from?: string[];
  access?: string;
  permissions?: AgentPlanPermissions;
  instructions?: {
    role?: string;
    goal?: string;
    method?: string;
    desired_output?: string;
  };
};

export type HubAgent = {
  id: string;
  name: string;
  description: string | null;
  category: string | null;
  objective: string | null;
  agent_kind: string;
  hub_status: string;
  channel: string;
  execution_mode: string;
  is_active: boolean;
  system_prompt: string | null;
  plan?: AgentPlan;
  tools_json?: Record<string, unknown> | null;
  created_at: string | null;
  health?: string | null;
  credits_month?: number | null;
  runs_month?: number | null;
  last_run_at?: string | null;
  deleted_at?: string | null;
};

export type AgentExecution = {
  id: string;
  agent_id: string | null;
  marketplace_id: string | null;
  status: string;
  trigger_type: string;
  title?: string | null;
  unread?: boolean;
  agent_name?: string | null;
  source?: string | null;
  input_json: Record<string, unknown> | null;
  output_json: Record<string, unknown> | null;
  error: string | null;
  model_provider: string | null;
  model_name: string | null;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number | null;
  duration_ms: number | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
  visibility?: string | null;
  shared_with_me?: boolean;
};

export type AttentionItem = {
  id: string;
  kind: string;
  severity: string;
  status: string;
  title: string;
  description: string | null;
  recommended_action: string | null;
  href: string | null;
  source_type: string | null;
  source_id: string | null;
  agent_id: string | null;
  execution_id: string | null;
  workflow_run_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  resolved_at: string | null;
};

export type InboxItem = {
  id: string;
  kind: string;
  status: string;
  title: string;
  body: string | null;
  channel: string | null;
  agent_id: string | null;
  execution_id: string | null;
  href: string | null;
  unread?: boolean;
  agent_name?: string | null;
  source?: string | null;
  output_json?: Record<string, unknown> | null;
  created_at: string | null;
  resolved_at: string | null;
};

export function getAgentHubOverview() {
  return api.get<AgentHubOverview>("/v1/agent-hub/overview");
}

export function getAgentHubMarketplace() {
  return api.get<{
    items: AgentHubMarketplaceAgent[];
    metrics: AgentHubOverview["metrics"];
  }>("/v1/agent-hub/marketplace");
}

export function listHubAgents(params?: {
  q?: string;
  objective?: string;
  status?: string;
  view?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.objective) qs.set("objective", params.objective);
  if (params?.status) qs.set("status", params.status);
  if (params?.view) qs.set("view", params.view);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: HubAgent[] }>(`/v1/agent-hub/agents${suffix}`);
}

export function createHubAgent(body: {
  name: string;
  description?: string;
  objective?: string;
  category?: string;
  system_prompt?: string;
  channel?: string;
  publish?: boolean;
  plan?: AgentPlan;
  starting_point?: string;
}) {
  return api.post<HubAgent>("/v1/agent-hub/agents", body);
}

export function updateHubAgent(
  id: string,
  body: Partial<{
    name: string;
    description: string | null;
    objective: string;
    category: string;
    system_prompt: string;
    hub_status: string;
    is_active: boolean;
    plan: AgentPlan;
    publish: boolean;
  }>,
) {
  return api.patch<HubAgent>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}`,
    body,
  );
}

export function restoreHubAgent(id: string) {
  return api.post<HubAgent>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}/restore`,
    {},
  );
}

export function softDeleteHubAgent(id: string) {
  return updateHubAgent(id, { hub_status: "deleted", is_active: false });
}

export function getHubAgent(id: string) {
  return api.get<{ agent: HubAgent; executions: AgentExecution[] }>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}`,
  );
}

export function duplicateHubAgent(id: string) {
  return api.post<HubAgent>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}/duplicate`,
    {},
  );
}

export function testHubAgent(
  id: string,
  body: {
    prompt?: string;
    inputs?: Record<string, unknown>;
    simulated?: boolean;
  },
) {
  return api.post<AgentExecution>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}/test`,
    body,
  );
}

export function listAgentExecutions(params?: {
  status?: string;
  agent_id?: string;
  trigger_type?: string;
  unread?: boolean;
  q?: string;
  owner?: "me" | "shared" | "all";
  visibility?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.agent_id) qs.set("agent_id", params.agent_id);
  if (params?.trigger_type) qs.set("trigger_type", params.trigger_type);
  if (params?.unread === true) qs.set("unread", "true");
  if (params?.unread === false) qs.set("unread", "false");
  if (params?.q) qs.set("q", params.q);
  if (params?.owner) qs.set("owner", params.owner);
  if (params?.visibility) qs.set("visibility", params.visibility);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: AgentExecution[] }>(
    `/v1/agent-hub/executions${suffix}`,
  );
}

export function runHubAgent(
  id: string,
  body: {
    prompt?: string;
    inputs?: Record<string, unknown>;
    trigger_type?: string;
  },
) {
  return api.post<AgentExecution>(
    `/v1/agent-hub/agents/${encodeURIComponent(id)}/run`,
    body,
  );
}

export type AgentExecutionExport = {
  content_type?: string;
  filename?: string;
  content?: string;
};

export async function exportAgentExecution(
  id: string,
  format: "pdf" | "txt" = "pdf",
): Promise<AgentExecutionExport | Blob> {
  const path = `/v1/agent-hub/executions/${encodeURIComponent(id)}/export?format=${format}`;
  if (format === "pdf") {
    return apiBlob(path);
  }
  return api.get<AgentExecutionExport>(path);
}

export function patchAgentExecution(
  id: string,
  body: {
    title?: string;
    unread?: boolean;
    status?: string;
    visibility?: string;
    shared_with_me?: boolean;
    shared_with_user_ids?: string[];
  },
) {
  return api.patch<AgentExecution>(
    `/v1/agent-hub/executions/${encodeURIComponent(id)}`,
    body,
  );
}

export function activateMarketplaceAgent(marketplaceId: string) {
  return api.post<{
    install: { marketplace_id: string; status: string; agent_id: string | null };
    agent: HubAgent;
  }>(`/v1/agent-hub/marketplace/${encodeURIComponent(marketplaceId)}/activate`, {});
}

export function deactivateMarketplaceAgent(marketplaceId: string) {
  return api.post<{
    marketplace_id: string;
    status: string;
    agent_id: string | null;
  }>(
    `/v1/agent-hub/marketplace/${encodeURIComponent(marketplaceId)}/deactivate`,
    {},
  );
}

export function listAttention(params?: {
  status?: string;
  kind?: string;
  severity?: string;
  sync?: boolean;
}) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.kind) qs.set("kind", params.kind);
  if (params?.severity) qs.set("severity", params.severity);
  if (params?.sync === false) qs.set("sync", "false");
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{
    items: AttentionItem[];
    counts: {
      approvals: number;
      issues: number;
      high: number;
      medium: number;
      resolved: number;
    };
  }>(`/v1/agent-hub/attention${suffix}`);
}

export function patchAttention(id: string, body: { status: string }) {
  return api.patch<AttentionItem>(
    `/v1/agent-hub/attention/${encodeURIComponent(id)}`,
    body,
  );
}

export function listAgentInbox(params?: { status?: string; kind?: string }) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.kind) qs.set("kind", params.kind);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: InboxItem[] }>(`/v1/agent-hub/inbox${suffix}`);
}

export function createAgentInboxItem(body: {
  title: string;
  body?: string;
  kind?: string;
  agent_id?: string;
  channel?: string;
  href?: string;
}) {
  return api.post<InboxItem>("/v1/agent-hub/inbox", body);
}

export function patchAgentInboxItem(id: string, body: { status: string }) {
  return api.patch<InboxItem>(
    `/v1/agent-hub/inbox/${encodeURIComponent(id)}`,
    body,
  );
}

export type AgentHubBrandKit = {
  voice?: string;
  tagline?: string;
  colors?: string;
  do_dont?: string;
};

export type AgentHubIcp = {
  industries?: string;
  company_size?: string;
  buyer_roles?: string;
  pain_points?: string;
};

export function getAgentHubContext() {
  return api.get<{
    sections: { id: string; label: string }[];
    business: {
      name: string | null;
      website: string | null;
      support_email: string | null;
      support_phone: string | null;
      timezone: string | null;
      address: string | null;
    } | null;
    brand_kit?: AgentHubBrandKit | null;
    icp?: AgentHubIcp | null;
    sources: {
      id: string;
      name: string;
      source_type: string;
      status: string;
      description: string | null;
      created_at: string | null;
    }[];
    recommendations: { id: string; title: string; href: string }[];
  }>("/v1/agent-hub/context");
}

export function patchAgentHubContext(body: {
  brand_kit?: AgentHubBrandKit;
  icp?: AgentHubIcp;
}) {
  return api.patch<{ ok: boolean }>("/v1/agent-hub/context", body);
}

export function getAgentHubAnalytics() {
  return api.get<{
    total_agents: number;
    active_agents: number;
    inactive_agents: number;
    total_executions: number;
    successful_executions: number;
    failed_executions: number;
    success_rate_pct: number;
    tokens_consumed: number;
    estimated_cost_usd: number;
    workflows_active: number;
    inbox_pending: number;
  }>("/v1/agent-hub/analytics");
}
