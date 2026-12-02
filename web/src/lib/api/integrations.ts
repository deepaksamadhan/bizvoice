import { api } from "@/lib/api/client";

export type IntegrationConnection = {
  id: string;
  name: string;
  provider: string;
  status: string;
  base_url: string;
  auth_type: string;
  has_auth_secret: boolean;
  config_json: Record<string, unknown> | null;
  created_at: string | null;
  updated_at: string | null;
};

export type IntegrationAction = {
  id: string;
  connection_id: string;
  action_key: string;
  enabled: boolean;
  http_method: string;
  path: string;
  created_at: string | null;
};

export type IntegrationLog = {
  id: string;
  action_key: string;
  status: string;
  http_status: number | null;
  request_url: string | null;
  error: string | null;
  duration_ms: number | null;
  created_at: string | null;
};

export function listIntegrationConnections() {
  return api.get<{ items: IntegrationConnection[] }>(
    "/v1/integrations/connections",
  );
}

export function createIntegrationConnection(body: {
  name: string;
  base_url: string;
  provider?: string;
  auth_type?: string;
  auth_secret?: string;
  status?: string;
}) {
  return api.post<IntegrationConnection>(
    "/v1/integrations/connections",
    body,
  );
}

export function deleteIntegrationConnection(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/integrations/connections/${encodeURIComponent(id)}`,
  );
}

export function listIntegrationActions(connectionId: string) {
  return api.get<{ items: IntegrationAction[] }>(
    `/v1/integrations/connections/${encodeURIComponent(connectionId)}/actions`,
  );
}

export function createIntegrationAction(
  connectionId: string,
  body: {
    action_key: string;
    path: string;
    http_method?: string;
    enabled?: boolean;
  },
) {
  return api.post<IntegrationAction>(
    `/v1/integrations/connections/${encodeURIComponent(connectionId)}/actions`,
    body,
  );
}

export function listIntegrationLogs(limit = 30) {
  return api.get<{ items: IntegrationLog[] }>(
    `/v1/integrations/logs?limit=${limit}`,
  );
}

export function listIntegrationCatalog() {
  return api.get<{ items: string[]; notes?: Record<string, string> }>(
    "/v1/integrations/actions/catalog",
  );
}

export function dispatchIntegration(body: {
  action_key: string;
  payload?: Record<string, unknown>;
}) {
  return api.post<{
    ok: boolean;
    status: string;
    error?: string | null;
    http_status?: number | null;
  }>("/v1/integrations/dispatch", body);
}

export type IntegrationPreset = {
  key: string;
  label: string;
  description: string;
  provider: string;
  actions: { action_key: string; http_method: string; path: string }[];
};

export function listIntegrationPresets() {
  return api.get<{ items: IntegrationPreset[] }>("/v1/integrations/presets");
}

export function applyBizCrmPreset(body: {
  base_url: string;
  auth_secret?: string;
  name?: string;
}) {
  return api.post<{
    created: boolean;
    connection: IntegrationConnection;
    actions: IntegrationAction[];
  }>("/v1/integrations/presets/biz-crm", body);
}
