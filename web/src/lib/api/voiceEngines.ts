import { api } from "@/lib/api/client";

export type VoiceEngineId =
  | "economy"
  | "economy_a"
  | "economy_b"
  | "premium_realtime";

export type VoiceEngineInfo = {
  engine: VoiceEngineId | string;
  label: string;
  tagline?: string | null;
  architecture: string;
  description?: string | null;
  status: "available" | "not_configured" | "not_implemented" | string;
  selection:
    | "active_for_production"
    | "available_for_testing"
    | "not_configured"
    | "not_implemented"
    | string;
  provider: string;
  model: string | null;
  inbound_api: string;
  estimated_cost_per_minute?: {
    currency: string;
    amount: number;
    label: string;
    model: string;
  } | null;
  notes: string | null;
  webhook_hint: string | null;
};

export type VoiceEnginesCatalog = {
  tenant_id: string;
  voice_enabled: boolean;
  production_engine: VoiceEngineId | string;
  default_for_new_tenants: VoiceEngineId | string;
  engines: VoiceEngineInfo[];
};

export function getVoiceEngines() {
  return api.get<VoiceEnginesCatalog>("/v1/voice/engines");
}

export function setProductionVoiceEngine(engine: string) {
  return api.put<{
    ok: boolean;
    unchanged?: boolean;
    previous_engine?: string;
    production_engine: string;
    note?: string;
  }>("/v1/voice/engines/production", { engine });
}

export type TestCallStartResult = {
  ok: boolean;
  id: string;
  status: string;
  provider_ref: string;
  engine: string;
  is_test: boolean;
  production_engine: string;
  production_engine_unchanged: boolean;
  limitation?: string;
};

export type TestCallReport = {
  call_id: string;
  is_test: boolean;
  exclude_from_production_billing: boolean;
  engine: string;
  engine_label: string;
  provider: string | null;
  model: string | null;
  architecture: string | null;
  outbound_transport: string;
  limitation: string;
  status: string;
  success: boolean;
  error?: string | null;
  hangup_cause?: string | null;
  hangup_source?: string | null;
  direction: string;
  from_e164: string | null;
  to_e164: string | null;
  duration_sec: number | null;
  started_at: string | null;
  ended_at: string | null;
  asr_usage: null;
  llm_usage: Record<string, number | null | undefined>;
  tts_usage: null;
  ai_cost: Record<string, unknown> | null;
  economy_quote?: Record<string, unknown> | null;
  telephony_cost: Record<string, unknown> | null;
  total_estimated_cost: {
    currency: string | null;
    amount: number | null;
    by_currency?: Record<string, number>;
    available: boolean;
    note?: string | null;
  };
  estimated_cost_per_connected_minute: {
    currency: string | null;
    amount: number | null;
    note: string | null;
  };
  production_engine_unchanged: boolean;
  voice_engine_requested: string;
};

export function startVoiceTestCall(body: {
  engine: string;
  to: string;
  confirm: boolean;
}) {
  return api.post<TestCallStartResult>("/v1/voice/test-calls", body);
}

export function getVoiceTestCallReport(callId: string) {
  return api.get<{
    ok: boolean;
    report: TestCallReport;
    status: string;
    telephony_pending?: boolean;
  }>(`/v1/voice/test-calls/${encodeURIComponent(callId)}`);
}
