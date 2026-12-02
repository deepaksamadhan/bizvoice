import { api } from "@/lib/api/client";

export type OrganizationItem = {
  id: string;
  name: string;
  status: string;
  created_at: string | null;
  tenant_count?: number;
};

export type OrganizationTenant = {
  id: string;
  name: string;
  status: string;
  whatsapp_enabled: boolean;
  voice_enabled: boolean;
  current: boolean;
};

export function getOrganization(orgId: string) {
  return api.get<OrganizationItem>(
    `/v1/organizations/${encodeURIComponent(orgId)}`,
  );
}

export function updateOrganization(orgId: string, body: { name?: string }) {
  return api.patch<OrganizationItem>(
    `/v1/organizations/${encodeURIComponent(orgId)}`,
    body,
  );
}

export function listOrganizationTenants(orgId: string) {
  return api.get<{ organization_id: string; items: OrganizationTenant[] }>(
    `/v1/organizations/${encodeURIComponent(orgId)}/tenants`,
  );
}
