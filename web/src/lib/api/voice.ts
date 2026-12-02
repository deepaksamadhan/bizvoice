import { api } from "@/lib/api/client";

export type CallCostPart = {
  provider?: string;
  currency?: string;
  amount?: number | null;
  estimated?: boolean;
  model_family?: string;
  note?: string;
  parts?: Record<string, number>;
  usage?: Record<string, number>;
};

export type CallCost = {
  openai?: CallCostPart | null;
  vobiz?: CallCostPart | null;
  economy_quote?: CallCostPart | null;
  total?: {
    currency?: string;
    amount?: number | null;
    by_currency?: Record<string, number>;
  } | null;
  available?: boolean;
  pricing_model?: string;
};

export type VoiceCallItem = {
  id: string;
  tenant_id: string;
  provider_call_id: string;
  direction: string;
  from_e164: string | null;
  to_e164: string | null;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  duration_sec: number | null;
  summary: string | null;
  transfer_requested: boolean;
  cost?: CallCost | null;
  recording_url?: string | null;
  recording_play_url?: string | null;
};

export type VoiceTranscriptLine = {
  id: string;
  role: string;
  text: string;
  created_at: string | null;
};

export type VoiceNumberItem = {
  id: string;
  tenant_id: string;
  e164: string;
  provider: string;
  direction: string;
  is_active: boolean;
  created_at: string | null;
};

export function listCalls(limit = 50) {
  return api.get<{ items: VoiceCallItem[] }>("/v1/calls", { query: { limit } });
}

export function getCall(callId: string) {
  return api.get<{ call: VoiceCallItem; messages: VoiceTranscriptLine[] }>(
    `/v1/calls/${encodeURIComponent(callId)}`,
  );
}

export function listVoiceNumbers(tenantId: string) {
  return api.get<{ items: VoiceNumberItem[] }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/voice-numbers`,
  );
}

export function createVoiceNumber(
  tenantId: string,
  body: { e164: string; provider?: string; direction?: string; is_active?: boolean },
) {
  return api.post<{ ok: boolean; id: string; e164: string }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/voice-numbers`,
    body,
  );
}

export function updateVoiceNumber(
  tenantId: string,
  numberId: string,
  body: Partial<{
    e164: string;
    provider: string;
    direction: string;
    is_active: boolean;
  }>,
) {
  return api.patch<{ ok: boolean; id: string; e164: string; is_active: boolean }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/voice-numbers/${encodeURIComponent(numberId)}`,
    body,
  );
}
