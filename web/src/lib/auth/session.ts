/** Browser session for console auth (C2). sessionStorage only — no secrets in cookies yet. */

const TOKEN_KEY = "bv_access_token";
const REFRESH_KEY = "bv_refresh_token";
const TENANT_KEY = "bv_tenant_id";

export type AuthTenant = {
  id: string;
  name: string;
  status: string;
  role: string;
  whatsapp_enabled?: boolean;
  voice_enabled?: boolean;
};

/** Raw row from GET /v1/auth/tenants */
export type AuthTenantApiRow = {
  tenant_id: string;
  name: string;
  status: string;
  role: string;
};

export type AuthUser = {
  id: string;
  email: string;
  full_name: string | null;
  status: string;
  is_platform_admin?: boolean;
};

function canUseStorage(): boolean {
  return typeof window !== "undefined" && typeof sessionStorage !== "undefined";
}

export function getAccessToken(): string | null {
  if (!canUseStorage()) return null;
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setAccessToken(token: string): void {
  if (!canUseStorage()) return;
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function getRefreshToken(): string | null {
  if (!canUseStorage()) return null;
  return sessionStorage.getItem(REFRESH_KEY);
}

export function setRefreshToken(token: string): void {
  if (!canUseStorage()) return;
  sessionStorage.setItem(REFRESH_KEY, token);
}

export function getTenantId(): string | null {
  if (!canUseStorage()) return null;
  return sessionStorage.getItem(TENANT_KEY);
}

export function setTenantId(tenantId: string): void {
  if (!canUseStorage()) return;
  sessionStorage.setItem(TENANT_KEY, tenantId);
}

export function clearAuthSession(): void {
  if (!canUseStorage()) return;
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
  sessionStorage.removeItem(TENANT_KEY);
}

export function isAuthenticated(): boolean {
  return Boolean(getAccessToken());
}
