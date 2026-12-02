import { api, apiBlob, apiUpload } from "@/lib/api/client";

export type PipelineStage = {
  id: string;
  pipeline_id: string;
  name: string;
  position: number;
  is_closed_won: boolean;
  is_closed_lost: boolean;
  probability: number;
  color: string | null;
};

export type PipelineItem = {
  id: string;
  name: string;
  is_default: boolean;
  stages: PipelineStage[];
  created_at: string | null;
  updated_at: string | null;
};

export type LeadItem = {
  id: string;
  title: string;
  contact_id: string | null;
  company_id: string | null;
  status: string;
  source: string | null;
  owner_user_id?: string | null;
  metadata?: Record<string, unknown> | null;
  created_at: string | null;
  updated_at: string | null;
};

export type LeadCallMessage = {
  id: string;
  role: string;
  text: string;
  created_at: string | null;
};

export type LeadCallCost = {
  openai?: {
    provider?: string;
    currency?: string;
    amount?: number | null;
    estimated?: boolean;
    note?: string;
  } | null;
  vobiz?: {
    provider?: string;
    currency?: string;
    amount?: number | null;
    estimated?: boolean;
    note?: string;
  } | null;
  total?: {
    currency?: string;
    amount?: number | null;
    by_currency?: Record<string, number>;
  } | null;
  available?: boolean;
};

export type LeadCallItem = {
  id: string;
  provider_call_id: string;
  direction: string;
  from_e164: string | null;
  to_e164: string | null;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  duration_sec: number | null;
  summary: string | null;
  recording_url: string | null;
  recording_play_url?: string | null;
  cost?: LeadCallCost | null;
  messages: LeadCallMessage[];
};

export type LeadDetail = LeadItem & {
  details: {
    full_name?: string | null;
    mobile?: string | null;
    email?: string | null;
    scheme_details?: string | null;
    sector?: string | null;
    industry?: string | null;
    age?: string | null;
    city?: string | null;
    state?: string | null;
    country?: string | null;
    pincode?: string | null;
    notes?: string | null;
    direction?: string | null;
  };
  contact: {
    id: string;
    full_name: string | null;
    phone_e164: string | null;
    email: string | null;
    company: string | null;
    lifecycle_status: string;
    metadata: Record<string, unknown> | null;
  } | null;
  company: { id: string; name: string } | null;
  calls: LeadCallItem[];
  timeline: Array<{
    kind: string;
    id: string;
    activity_type?: string;
    subject?: string | null;
    body?: string | null;
    occurred_at?: string | null;
    source_type?: string | null;
    source_id?: string | null;
  }>;
};

export type DealPriority = "low" | "medium" | "high";

export type DealItem = {
  id: string;
  name: string;
  pipeline_id: string;
  stage_id: string;
  contact_id: string | null;
  company_id: string | null;
  lead_id: string | null;
  amount: number | null;
  currency: string;
  expected_close_date: string | null;
  status: string;
  deal_type: string | null;
  priority: DealPriority | string | null;
  description: string | null;
  closed_lost_reason: string | null;
  closed_won_reason: string | null;
  owner_user_id: string | null;
  soft_deleted_at: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export function weightedDealAmount(
  amount: number | null | undefined,
  probability: number | null | undefined,
): number {
  if (amount == null || !Number.isFinite(amount)) return 0;
  const pct = probability ?? 0;
  return Math.round(amount * pct) / 100;
}

export function listPipelines() {
  return api.get<{ items: PipelineItem[] }>("/v1/pipelines");
}

export function createPipeline(body: { name: string; is_default?: boolean }) {
  return api.post<PipelineItem>("/v1/pipelines", body);
}

export function updatePipeline(
  id: string,
  body: Partial<{ name: string; is_default: boolean }>,
) {
  return api.patch<PipelineItem>(
    `/v1/pipelines/${encodeURIComponent(id)}`,
    body,
  );
}

export function deletePipeline(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/pipelines/${encodeURIComponent(id)}`,
  );
}

export function createPipelineStage(
  pipelineId: string,
  body: {
    name: string;
    position?: number;
    is_closed_won?: boolean;
    is_closed_lost?: boolean;
    probability?: number;
    color?: string | null;
  },
) {
  return api.post<PipelineStage>(
    `/v1/pipelines/${encodeURIComponent(pipelineId)}/stages`,
    body,
  );
}

export function updatePipelineStage(
  pipelineId: string,
  stageId: string,
  body: Partial<{
    name: string;
    position: number;
    is_closed_won: boolean;
    is_closed_lost: boolean;
    probability: number;
    color: string | null;
  }>,
) {
  return api.patch<PipelineStage>(
    `/v1/pipelines/${encodeURIComponent(pipelineId)}/stages/${encodeURIComponent(stageId)}`,
    body,
  );
}

export function listLeads(params?: {
  status?: string;
  q?: string;
  contact_id?: string;
  company_id?: string;
  owner_user_id?: string;
  unassigned?: boolean;
  limit?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.q) qs.set("q", params.q);
  if (params?.contact_id) qs.set("contact_id", params.contact_id);
  if (params?.company_id) qs.set("company_id", params.company_id);
  if (params?.owner_user_id) qs.set("owner_user_id", params.owner_user_id);
  if (params?.unassigned) qs.set("unassigned", "true");
  if (params?.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: LeadItem[] }>(`/v1/leads${suffix}`);
}

export function createLead(body: {
  title: string;
  contact_id?: string | null;
  company_id?: string | null;
  status?: string;
  source?: string | null;
  metadata?: Record<string, unknown> | null;
}) {
  return api.post<LeadItem>("/v1/leads", body);
}

export function getLead(id: string) {
  return api.get<LeadDetail>(`/v1/leads/${encodeURIComponent(id)}`);
}

/** Auth-fetch recording bytes and return a blob: URL for <audio>. */
export async function fetchCallRecordingObjectUrl(
  callId: string,
): Promise<string | null> {
  const { getApiBaseUrl } = await import("@/lib/env");
  const { getAccessToken, getTenantId } = await import("@/lib/auth/session");
  const base = getApiBaseUrl();
  const token = getAccessToken();
  const tenant = getTenantId();
  if (!token) return null;
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    Accept: "audio/*,application/octet-stream",
  };
  if (tenant) headers["X-BizVoice-Tenant"] = tenant;
  try {
    const res = await fetch(
      `${base}/v1/calls/${encodeURIComponent(callId)}/recording`,
      { headers, cache: "no-store" },
    );
    if (!res.ok) return null;
    const blob = await res.blob();
    // Ensure <audio> gets a playable MIME even if the proxy returns octet-stream.
    const typed =
      blob.type && blob.type.startsWith("audio/")
        ? blob
        : new Blob([blob], { type: "audio/wav" });
    return URL.createObjectURL(typed);
  } catch {
    return null;
  }
}

export function updateLead(
  id: string,
  body: Partial<{ title: string; status: string; source: string | null }>,
) {
  return api.patch<LeadItem>(`/v1/leads/${encodeURIComponent(id)}`, body);
}

export function deleteLead(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/leads/${encodeURIComponent(id)}`);
}

export function listDeals(params?: {
  pipeline_id?: string;
  stage_id?: string;
  status?: string;
  contact_id?: string;
  company_id?: string;
  lead_id?: string;
  owner_user_id?: string;
  q?: string;
  deal_type?: string;
  deleted_only?: boolean;
  sort?: string;
  sort_dir?: "asc" | "desc";
  limit?: number;
  offset?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.pipeline_id) qs.set("pipeline_id", params.pipeline_id);
  if (params?.stage_id) qs.set("stage_id", params.stage_id);
  if (params?.status) qs.set("status", params.status);
  if (params?.contact_id) qs.set("contact_id", params.contact_id);
  if (params?.company_id) qs.set("company_id", params.company_id);
  if (params?.lead_id) qs.set("lead_id", params.lead_id);
  if (params?.owner_user_id) qs.set("owner_user_id", params.owner_user_id);
  if (params?.q) qs.set("q", params.q);
  if (params?.deal_type) qs.set("deal_type", params.deal_type);
  if (params?.deleted_only) qs.set("deleted_only", "true");
  if (params?.sort) qs.set("sort", params.sort);
  if (params?.sort_dir) qs.set("sort_dir", params.sort_dir);
  if (params?.limit != null) qs.set("limit", String(params.limit));
  if (params?.offset != null) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: DealItem[]; total: number }>(`/v1/deals${suffix}`);
}

export function getDeal(id: string) {
  return api.get<DealItem>(`/v1/deals/${encodeURIComponent(id)}`);
}

export function updateDeal(
  id: string,
  body: Partial<{
    name: string;
    amount: number | string | null;
    currency: string;
    status: string;
    contact_id: string | null;
    company_id: string | null;
    lead_id: string | null;
    owner_user_id: string | null;
    deal_type: string | null;
    priority: string | null;
    description: string | null;
    closed_lost_reason: string | null;
    closed_won_reason: string | null;
    clear_contact_id: boolean;
    clear_company_id: boolean;
    clear_lead_id: boolean;
    clear_owner_user_id: boolean;
    clear_expected_close_date: boolean;
    expected_close_date: string | null;
  }>,
) {
  return api.patch<DealItem>(`/v1/deals/${encodeURIComponent(id)}`, body);
}

export function createDeal(body: {
  name: string;
  pipeline_id?: string;
  stage_id?: string;
  contact_id?: string | null;
  company_id?: string | null;
  lead_id?: string | null;
  amount?: number | string | null;
  currency?: string;
  expected_close_date?: string | null;
  owner_user_id?: string | null;
  deal_type?: string | null;
  priority?: string | null;
  description?: string | null;
}) {
  return api.post<DealItem>("/v1/deals", body);
}

export function moveDealStage(id: string, stage_id: string) {
  return api.patch<DealItem>(`/v1/deals/${encodeURIComponent(id)}/stage`, {
    stage_id,
  });
}

export function deleteDeal(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/deals/${encodeURIComponent(id)}`);
}

export function restoreDeal(id: string) {
  return api.post<DealItem>(`/v1/deals/${encodeURIComponent(id)}/restore`, {});
}

export function bulkDeals(body: {
  action: "delete" | "restore" | "change_stage" | "assign";
  ids: string[];
  stage_id?: string | null;
  owner_user_id?: string | null;
}) {
  return api.post<{ ok: boolean; count: number }>("/v1/deals/bulk", body);
}

export function importDealsCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<{
    ok: boolean;
    import_batch_id: string;
    created: number;
    errors: { row: number; error: string }[];
    error_count: number;
  }>("/v1/deals/import", form);
}

export async function exportDealsCsv(params?: {
  pipeline_id?: string;
  owner_user_id?: string;
  q?: string;
  deleted_only?: boolean;
}): Promise<Blob> {
  const qs = new URLSearchParams();
  if (params?.pipeline_id) qs.set("pipeline_id", params.pipeline_id);
  if (params?.owner_user_id) qs.set("owner_user_id", params.owner_user_id);
  if (params?.q) qs.set("q", params.q);
  if (params?.deleted_only) qs.set("deleted_only", "true");
  const suffix = qs.toString() ? `?${qs}` : "";
  return apiBlob(`/v1/deals/export${suffix}`);
}
