import { api } from "@/lib/api/client";

/* ---- Knowledge ---- */
export type KnowledgeItem = {
  id: string;
  title: string;
  source: string;
  source_id: string | null;
  content: string;
  has_embedding: boolean;
  created_at: string | null;
};

export type KnowledgeSourceItem = {
  id: string;
  name: string;
  source_type: string;
  status: string;
  description: string | null;
  metadata?: Record<string, unknown> | null;
  chunk_count?: number | null;
  created_at: string | null;
  updated_at: string | null;
};

export function listKnowledge(sourceId?: string) {
  const q = sourceId
    ? `?source_id=${encodeURIComponent(sourceId)}`
    : "";
  return api.get<{ items: KnowledgeItem[] }>(`/v1/knowledge${q}`);
}

export function listKnowledgeSources() {
  return api.get<{ items: KnowledgeSourceItem[] }>("/v1/knowledge/sources");
}

export function createKnowledgeSource(body: {
  name: string;
  source_type?: string;
  description?: string;
  metadata?: Record<string, unknown> | null;
}) {
  return api.post<KnowledgeSourceItem>("/v1/knowledge/sources", body);
}

export function patchKnowledgeSource(
  id: string,
  body: Partial<{
    name: string;
    description: string | null;
    source_type: string;
    metadata: Record<string, unknown> | null;
  }>,
) {
  return api.patch<KnowledgeSourceItem>(
    `/v1/knowledge/sources/${encodeURIComponent(id)}`,
    body,
  );
}

export function deleteKnowledgeSource(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/knowledge/sources/${encodeURIComponent(id)}`,
  );
}

export function ingestKnowledgeSource(
  sourceId: string,
  documents: { title: string; text: string; source?: string }[],
  replace = false,
) {
  return api.post<{ ok: boolean; count: number; replaced?: boolean }>(
    `/v1/knowledge/sources/${encodeURIComponent(sourceId)}/ingest`,
    { documents, replace },
  );
}

export function ingestKnowledgeUrl(
  sourceId: string,
  body: { url: string; title?: string; replace?: boolean },
) {
  return api.post<{
    ok: boolean;
    count: number;
    url?: string;
    title?: string;
    replaced?: boolean;
  }>(`/v1/knowledge/sources/${encodeURIComponent(sourceId)}/ingest-url`, {
    url: body.url,
    title: body.title,
    replace: body.replace ?? false,
  });
}

export function ingestKnowledge(
  documents: { title: string; text: string; source?: string }[],
  opts?: { source_id?: string; replace_source?: boolean },
) {
  return api.post<{ ok: boolean; count: number }>("/v1/knowledge/ingest", {
    documents,
    source_id: opts?.source_id,
    replace_source: opts?.replace_source ?? false,
  });
}

export function searchKnowledge(
  query: string,
  top_k = 5,
  source_ids?: string[],
) {
  return api.post<{
    hits: {
      id?: string;
      title: string;
      content: string;
      source?: string;
      source_id?: string | null;
    }[];
  }>("/v1/knowledge/search", {
    query,
    top_k,
    source_ids: source_ids?.length ? source_ids : undefined,
  });
}

export function deleteKnowledge(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/knowledge/${encodeURIComponent(id)}`);
}

/* ---- Contacts ---- */
export type ContactItem = {
  id: string;
  full_name: string | null;
  phone_e164: string | null;
  email: string | null;
  company: string | null;
  notes: string | null;
  created_at: string | null;
};

export function listContacts(q?: string) {
  return api.get<{ items: ContactItem[] }>("/v1/contacts", {
    query: q ? { q } : undefined,
  });
}

export function createContact(body: Partial<ContactItem>) {
  return api.post<ContactItem>("/v1/contacts", body);
}

export function deleteContact(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/contacts/${encodeURIComponent(id)}`);
}

/* ---- Campaigns ---- */
export type CampaignItem = {
  id: string;
  name: string;
  channel: string;
  status: string;
  message_template: string | null;
  template_name?: string | null;
  language_code?: string | null;
  scheduled_at: string | null;
  stats: Record<string, number> | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string | null;
  updated_at?: string | null;
  goal?: string | null;
  audience_json?: Record<string, unknown> | null;
  messaging_json?: Record<string, unknown> | null;
  budget?: number | null;
  spend?: number | null;
  start_at?: string | null;
  end_at?: string | null;
  owner_id?: string | null;
  folder_id?: string | null;
  canvas_json?: {
    nodes?: Array<Record<string, unknown>>;
    edges?: Array<Record<string, unknown>>;
  } | null;
  brief_files?: unknown[] | null;
  notes?: string | null;
  color?: string | null;
  create_path?: string | null;
};

export type CampaignFolderItem = {
  id: string;
  name: string;
  parent_id: string | null;
  created_at: string | null;
  updated_at?: string | null;
};

export type CampaignAssetItem = {
  id: string;
  campaign_id: string | null;
  name: string;
  asset_type: string;
  status: string;
  due_at: string | null;
  publish_at: string | null;
  owner_id: string | null;
  external_ref: string | null;
  content_json: Record<string, unknown> | null;
  board_stage: string | null;
  created_at: string | null;
  updated_at?: string | null;
};

export type CampaignApprovalItem = {
  id: string;
  campaign_id: string | null;
  asset_id: string | null;
  status: string;
  requested_by: string | null;
  assigned_to: string | null;
  notes: string | null;
  created_at: string | null;
};

export type CampaignRecipient = {
  id: string;
  campaign_id: string;
  contact_id: string | null;
  phone_e164: string;
  status: string;
  error: string | null;
  provider_message_id: string | null;
  sent_at: string | null;
  created_at: string | null;
};

export function listCampaigns(params?: { status?: string }) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: CampaignItem[] }>(`/v1/campaigns${suffix}`);
}

export function getCampaign(id: string) {
  return api.get<CampaignItem>(`/v1/campaigns/${encodeURIComponent(id)}`);
}

export function createCampaign(body: {
  name: string;
  channel?: string;
  status?: string;
  message_template?: string;
  template_name?: string;
  language_code?: string;
  goal?: string;
  notes?: string;
  start_at?: string;
  end_at?: string;
  create_path?: string;
  folder_id?: string;
  canvas_json?: Record<string, unknown>;
}) {
  return api.post<CampaignItem>("/v1/campaigns", body);
}

export function updateCampaign(
  id: string,
  body: Partial<{
    name: string;
    status: string;
    message_template: string;
    template_name: string | null;
    language_code: string | null;
    goal: string | null;
    notes: string | null;
    start_at: string | null;
    end_at: string | null;
    folder_id: string | null;
    canvas_json: Record<string, unknown> | null;
    audience_json: Record<string, unknown> | null;
    messaging_json: Record<string, unknown> | null;
    color: string | null;
  }>,
) {
  return api.patch<CampaignItem>(`/v1/campaigns/${encodeURIComponent(id)}`, body);
}

export function deleteCampaign(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/campaigns/${encodeURIComponent(id)}`);
}

export function listCampaignRecipients(id: string, status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return api.get<{ items: CampaignRecipient[] }>(
    `/v1/campaigns/${encodeURIComponent(id)}/recipients${qs}`,
  );
}

export function addCampaignRecipients(
  id: string,
  body: { phones?: string[]; contact_ids?: string[] },
) {
  return api.post<{
    added: number;
    items: CampaignRecipient[];
    campaign: CampaignItem;
  }>(`/v1/campaigns/${encodeURIComponent(id)}/recipients`, body);
}

export function runCampaign(id: string, body?: { dry_run?: boolean; limit?: number }) {
  return api.post<{
    ok: boolean;
    campaign: CampaignItem;
    sent: number;
    failed: number;
    dry_run: boolean;
  }>(`/v1/campaigns/${encodeURIComponent(id)}/run`, body ?? {});
}

export function pauseCampaign(id: string) {
  return api.post<CampaignItem>(`/v1/campaigns/${encodeURIComponent(id)}/pause`, {});
}

export function cancelCampaign(id: string) {
  return api.post<CampaignItem>(`/v1/campaigns/${encodeURIComponent(id)}/cancel`, {});
}

/* ---- Marketing Studio ---- */
export function getStudioOverview() {
  return api.get<{
    stats: { total: number; live: number; draft: number };
    insights: Array<{
      id: string;
      title: string;
      body: string | null;
      severity: string;
      recommendation: string | null;
    }>;
    campaigns: CampaignItem[];
    pipeline: {
      contacts_influenced: number;
      attributed_revenue: number;
      message: string;
    };
  }>("/v1/marketing/studio/overview");
}

export function listCampaignFolders() {
  return api.get<{ items: CampaignFolderItem[] }>("/v1/marketing/folders");
}

export function createCampaignFolder(body: { name: string; parent_id?: string }) {
  return api.post<CampaignFolderItem>("/v1/marketing/folders", body);
}

export function deleteCampaignFolder(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/marketing/folders/${encodeURIComponent(id)}`);
}

export function listMarketingAssets(params?: {
  campaign_id?: string;
  asset_type?: string;
  status?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.campaign_id) qs.set("campaign_id", params.campaign_id);
  if (params?.asset_type) qs.set("asset_type", params.asset_type);
  if (params?.status) qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: CampaignAssetItem[] }>(`/v1/marketing/assets${suffix}`);
}

export function createMarketingAsset(body: {
  name: string;
  asset_type: string;
  campaign_id?: string;
  status?: string;
  due_at?: string;
  publish_at?: string;
  content_json?: Record<string, unknown>;
  board_stage?: string;
}) {
  return api.post<CampaignAssetItem>("/v1/marketing/assets", body);
}

export function updateMarketingAsset(
  id: string,
  body: Partial<{
    name: string;
    status: string;
    campaign_id: string | null;
    due_at: string | null;
    publish_at: string | null;
    content_json: Record<string, unknown>;
    board_stage: string | null;
  }>,
) {
  return api.patch<CampaignAssetItem>(
    `/v1/marketing/assets/${encodeURIComponent(id)}`,
    body,
  );
}

export function updateCampaignCanvas(id: string, canvas_json: Record<string, unknown>) {
  return api.put<CampaignItem>(
    `/v1/marketing/campaigns/${encodeURIComponent(id)}/canvas`,
    { canvas_json },
  );
}

export function updateCampaignBrief(
  id: string,
  body: Partial<{
    goal: string;
    audience_json: Record<string, unknown>;
    messaging_json: Record<string, unknown>;
    start_at: string;
    end_at: string;
    notes: string;
    brief_files: unknown[];
    budget: number;
    color: string;
    folder_id: string | null;
  }>,
) {
  return api.patch<CampaignItem>(
    `/v1/marketing/campaigns/${encodeURIComponent(id)}/brief`,
    body,
  );
}

export function cloneMarketingCampaign(
  id: string,
  body?: { name?: string; clone_assets?: boolean },
) {
  return api.post<CampaignItem>(
    `/v1/marketing/campaigns/${encodeURIComponent(id)}/clone`,
    body ?? {},
  );
}

export function generateMarketingCampaign(body: { prompt: string; name?: string }) {
  return api.post<{ campaign: CampaignItem; message: string }>(
    "/v1/marketing/campaigns/generate",
    body,
  );
}

export function getMarketingAnalyze() {
  return api.get<{
    attribution_model: string;
    attribution_note: string;
    topline: Record<string, number | null>;
    campaigns: CampaignItem[];
    asset_performance: Array<{
      asset_type: string;
      count: number;
      opens: number;
      clicks: number;
    }>;
    sections: string[];
  }>("/v1/marketing/analyze");
}

export function listMarketingApprovals(scope?: string) {
  const qs = scope ? `?scope=${encodeURIComponent(scope)}` : "";
  return api.get<{ items: CampaignApprovalItem[] }>(`/v1/marketing/approvals${qs}`);
}

/* ---- Calendar ---- */
export type CalendarEventItem = {
  id: string;
  title: string;
  description: string | null;
  starts_at: string | null;
  ends_at: string | null;
  contact_phone: string | null;
  status: string;
};

export function listCalendarEvents() {
  return api.get<{ items: CalendarEventItem[] }>("/v1/calendar/events");
}

export function createCalendarEvent(body: {
  title: string;
  description?: string;
  starts_at: string;
  ends_at?: string;
  contact_phone?: string;
}) {
  return api.post<CalendarEventItem>("/v1/calendar/events", body);
}

export function deleteCalendarEvent(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/calendar/events/${encodeURIComponent(id)}`,
  );
}

/* ---- Business ---- */
export type BusinessProfile = {
  tenant_id: string;
  legal_name: string | null;
  display_name: string | null;
  timezone: string | null;
  address: string | null;
  hours_json: Record<string, unknown> | null;
  website: string | null;
  support_email: string | null;
  support_phone: string | null;
  updated_at: string | null;
};

export function getBusinessProfile() {
  return api.get<BusinessProfile>("/v1/business/profile");
}

export function saveBusinessProfile(body: Partial<BusinessProfile>) {
  return api.put<BusinessProfile>("/v1/business/profile", body);
}

/* ---- Agents ---- */
export type AgentExecutionMode = "ai" | "flow" | "hybrid";

export type AgentItem = {
  id: string;
  name: string;
  channel: string;
  execution_mode: AgentExecutionMode;
  system_prompt: string | null;
  greeting: string | null;
  voice: string | null;
  locale: string | null;
  tools_json: string[] | Record<string, unknown> | null;
  is_default: boolean;
  is_active: boolean;
  published_version_id: string | null;
  created_at: string | null;
};

export type AgentVersionItem = {
  id: string;
  agent_id: string;
  version_number: number;
  status: string;
  execution_mode: AgentExecutionMode;
  config_json: Record<string, unknown> | null;
  system_prompt: string | null;
  greeting: string | null;
  voice: string | null;
  locale: string | null;
  change_note: string | null;
  created_at: string | null;
  published_at: string | null;
  tools?: AgentToolBinding[];
};

export type AgentChannelLink = {
  id: string;
  agent_id: string;
  channel: string;
  is_primary: boolean;
  created_at: string | null;
};

export type AgentToolBinding = {
  id: string;
  agent_version_id: string;
  tool_name: string;
  enabled: boolean;
};

export function listAgents() {
  return api.get<{ items: AgentItem[] }>("/v1/agents");
}

export function listAgentTools() {
  return api.get<{ items: { name: string; description?: string }[] }>(
    "/v1/agents/tools",
  );
}

export function createAgent(body: {
  name: string;
  channel?: string;
  execution_mode?: AgentExecutionMode;
  system_prompt?: string;
  greeting?: string;
  voice?: string;
  is_default?: boolean;
  publish?: boolean;
}) {
  return api.post<AgentItem>("/v1/agents", body);
}

export function updateAgent(
  id: string,
  body: Partial<{
    name: string;
    execution_mode: AgentExecutionMode;
    system_prompt: string;
    greeting: string;
    voice: string;
    is_default: boolean;
    is_active: boolean;
  }>,
) {
  return api.patch<AgentItem>(`/v1/agents/${encodeURIComponent(id)}`, body);
}

export function deleteAgent(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/agents/${encodeURIComponent(id)}`);
}

export function listAgentVersions(agentId: string) {
  return api.get<{ items: AgentVersionItem[] }>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions`,
  );
}

export function createAgentVersion(
  agentId: string,
  body?: {
    system_prompt?: string;
    greeting?: string;
    voice?: string;
    change_note?: string;
    execution_mode?: AgentExecutionMode;
    config_json?: Record<string, unknown> | null;
    locale?: string | null;
    tools?: string[];
    copy_from_published?: boolean;
  },
) {
  return api.post<AgentVersionItem>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions`,
    body ?? {},
  );
}

export function updateAgentVersion(
  agentId: string,
  versionId: string,
  body: Partial<{
    system_prompt: string;
    greeting: string;
    voice: string;
    change_note: string;
    execution_mode: AgentExecutionMode;
    config_json: Record<string, unknown> | null;
    locale: string | null;
  }>,
) {
  return api.patch<AgentVersionItem>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions/${encodeURIComponent(versionId)}`,
    body,
  );
}

export function publishAgentVersion(agentId: string, versionId: string) {
  return api.post<{ agent: AgentItem; version: AgentVersionItem }>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions/${encodeURIComponent(versionId)}/publish`,
    {},
  );
}

export function listAgentChannels(agentId: string) {
  return api.get<{ items: AgentChannelLink[] }>(
    `/v1/agents/${encodeURIComponent(agentId)}/channels`,
  );
}

export function replaceAgentChannels(
  agentId: string,
  channels: { channel: string; is_primary?: boolean }[],
) {
  return api.put<{ items: AgentChannelLink[] }>(
    `/v1/agents/${encodeURIComponent(agentId)}/channels`,
    { channels },
  );
}

export function listVersionTools(agentId: string, versionId: string) {
  return api.get<{ items: AgentToolBinding[]; available: string[] }>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions/${encodeURIComponent(versionId)}/tools`,
  );
}

export function replaceVersionTools(
  agentId: string,
  versionId: string,
  tools: { tool_name: string; enabled: boolean }[],
) {
  return api.put<{ items: AgentToolBinding[] }>(
    `/v1/agents/${encodeURIComponent(agentId)}/versions/${encodeURIComponent(versionId)}/tools`,
    { tools },
  );
}

/* ---- Analytics ---- */
export type AnalyticsModules = {
  contacts: number;
  companies: number;
  leads: number;
  deals: number;
  deals_open: number;
  conversations_open: number;
  tickets_open: number;
  campaigns: number;
  workflows: number;
  workflows_active: number;
  whatsapp_messages: number;
  voice_calls: number;
};

export type AnalyticsSummary = {
  period_days: number;
  calls: {
    total: number;
    completed: number;
    failed: number;
    outbound: number;
    transferred: number;
    minutes: number;
    success_rate: number;
  };
  whatsapp_messages: number;
  contacts: number;
  campaigns: number;
  modules: AnalyticsModules;
  daily_calls: { day: string | null; count: number }[];
};

export function getAnalyticsSummary(days = 30) {
  return api.get<AnalyticsSummary>("/v1/analytics/summary", {
    query: { days },
  });
}

export function getAnalyticsModules(days = 30) {
  return api.get<{ period_days: number; modules: AnalyticsModules }>(
    "/v1/analytics/modules",
    { query: { days } },
  );
}

/* ---- Outbound ---- */
export function placeOutboundCall(body: {
  to: string;
  purpose?: string;
  metadata?: Record<string, unknown>;
}) {
  return api.post<{ id: string; status: string; provider_ref: string }>(
    "/v1/outbound/calls",
    body,
  );
}

export function transferCall(
  callId: string,
  body?: { target?: string; reason?: string },
) {
  return api.post<{ ok: boolean; target?: string }>(
    `/v1/calls/${encodeURIComponent(callId)}/transfer`,
    body ?? {},
  );
}

export function hangupCall(callId: string) {
  return api.post<{ ok: boolean; id: string; status: string }>(
    `/v1/calls/${encodeURIComponent(callId)}/hangup`,
  );
}
