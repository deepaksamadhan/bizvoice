import { api } from "@/lib/api/client";

export type PermissionItem = {
  code: string;
  description: string;
};

export type RoleItem = {
  id: string;
  tenant_id: string;
  name: string;
  is_system: boolean;
  created_at: string | null;
  permission_codes?: string[];
};

export type MemberRoleRef = {
  id: string;
  name: string;
  is_system: boolean;
};

export type MemberItem = {
  user_id: string;
  email: string;
  full_name: string | null;
  status: string;
  membership_role: string;
  roles: MemberRoleRef[];
};

function tenantPath(tenantId: string, suffix: string) {
  return `/v1/tenants/${encodeURIComponent(tenantId)}${suffix}`;
}

export function listPermissions(tenantId: string) {
  return api.get<{ items: PermissionItem[] }>(
    tenantPath(tenantId, "/permissions"),
  );
}

export function listRoles(tenantId: string) {
  return api.get<{ items: RoleItem[] }>(tenantPath(tenantId, "/roles"));
}

export function createRole(tenantId: string, name: string) {
  return api.post<RoleItem & { ok: boolean }>(tenantPath(tenantId, "/roles"), {
    name,
  });
}

export function setRolePermissions(
  tenantId: string,
  roleId: string,
  permissionCodes: string[],
) {
  return api.put<RoleItem & { ok: boolean }>(
    tenantPath(tenantId, `/roles/${encodeURIComponent(roleId)}/permissions`),
    { permission_codes: permissionCodes },
  );
}

export function listMembers(tenantId: string) {
  return api.get<{ items: MemberItem[] }>(tenantPath(tenantId, "/members"));
}

export function setMemberRoles(
  tenantId: string,
  userId: string,
  roleIds: string[],
) {
  return api.put<{ ok: boolean; user_id: string; role_ids: string[] }>(
    tenantPath(tenantId, `/members/${encodeURIComponent(userId)}/roles`),
    { role_ids: roleIds },
  );
}

export function addMember(
  tenantId: string,
  body: { email: string; role: string; password?: string },
) {
  return api.post<{
    ok: boolean;
    user_id: string;
    email: string;
    role: string;
    created_user: boolean;
    temporary_password?: string;
  }>(tenantPath(tenantId, "/members"), body);
}
