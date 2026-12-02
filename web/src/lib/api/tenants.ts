import { api } from "@/lib/api/client";

export type TenantPlatformStatus = {
  openai_configured: boolean;
  whatsapp_verify_token_configured: boolean;
  whatsapp_app_secret_configured: boolean;
  whatsapp_auto_reply_env: boolean;
  webhook_path: string;
};

export type TenantDetail = {
  id: string;
  name: string;
  status: string;
  system_prompt: string | null;
  greeting: string | null;
  crm_webhook_url: string | null;
  whatsapp_enabled: boolean;
  voice_enabled: boolean;
  voice_engine?: string;
  whatsapp_auto_reply: boolean | null;
  whatsapp_auto_reply_effective: boolean;
  organization_id?: string | null;
  role: string | null;
  platform?: TenantPlatformStatus;
};

export type TenantUpdatePayload = {
  name?: string;
  system_prompt?: string | null;
  greeting?: string | null;
  crm_webhook_url?: string | null;
  whatsapp_enabled?: boolean;
  voice_enabled?: boolean;
  whatsapp_auto_reply?: boolean | null;
  status?: string;
};

export type ApiKeyItem = {
  id: string;
  name: string;
  key_prefix: string;
  created_by_user_id: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  created_at: string | null;
};

export type ApiKeyCreateResult = ApiKeyItem & {
  ok: boolean;
  api_key: string;
};

export function getTenant(tenantId: string) {
  return api.get<TenantDetail>(`/v1/tenants/${encodeURIComponent(tenantId)}`);
}

export function updateTenant(tenantId: string, body: TenantUpdatePayload) {
  return api.patch<{ ok: boolean; id: string }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}`,
    body,
  );
}

export function listApiKeys(tenantId: string) {
  return api.get<{ items: ApiKeyItem[] }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/api-keys`,
  );
}

export function createApiKey(tenantId: string, name: string) {
  return api.post<ApiKeyCreateResult>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/api-keys`,
    { name },
  );
}

export function revokeApiKey(tenantId: string, keyId: string) {
  return api.post<ApiKeyItem & { ok: boolean }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/api-keys/${encodeURIComponent(keyId)}/revoke`,
  );
}

export type WhatsAppAccountItem = {
  id: string;
  phone_number_id: string;
  business_account_id: string | null;
  display_phone_number: string | null;
  is_active: boolean;
  has_access_token: boolean;
  has_verify_token?: boolean;
  has_app_secret?: boolean;
  agent_id?: string | null;
};

export type WhatsAppAccountUpdatePayload = {
  business_account_id?: string | null;
  display_phone_number?: string | null;
  access_token?: string | null;
  verify_token?: string | null;
  app_secret?: string | null;
  is_active?: boolean;
  agent_id?: string | null;
};

export function listWhatsAppAccounts(tenantId: string) {
  return api.get<{ items: WhatsAppAccountItem[] }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/whatsapp-accounts`,
  );
}

export function createWhatsAppAccount(
  tenantId: string,
  body: {
    phone_number_id: string;
    business_account_id?: string | null;
    display_phone_number?: string | null;
    access_token?: string | null;
    verify_token?: string | null;
    app_secret?: string | null;
    agent_id?: string | null;
  },
) {
  return api.post<{ ok: boolean; id: string; phone_number_id: string }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/whatsapp-accounts`,
    body,
  );
}

export function updateWhatsAppAccount(
  tenantId: string,
  accountId: string,
  body: WhatsAppAccountUpdatePayload,
) {
  return api.patch<{
    ok: boolean;
    id: string;
    phone_number_id: string;
    has_access_token: boolean;
    has_verify_token?: boolean;
    has_app_secret?: boolean;
    agent_id?: string | null;
    is_active: boolean;
  }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/whatsapp-accounts/${encodeURIComponent(accountId)}`,
    body,
  );
}

export type WhatsAppHealth = {
  status: string;
  whatsapp?: {
    webhook_path: string;
    openai_configured: boolean;
    verify_token_configured: boolean;
    app_secret_configured: boolean;
    auto_reply_env: boolean;
    linked_accounts: number;
    accounts_with_verify_token: number;
    accounts_with_app_secret: number;
  };
};

export function getWhatsAppHealth() {
  return api.get<WhatsAppHealth>("/health");
}
