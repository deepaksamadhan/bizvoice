import { api } from "@/lib/api/client";

export type CrmViewItem = {
  id: string;
  object_type: string;
  name: string;
  view_type: string;
  filters: Record<string, unknown> | null;
  sort: Record<string, unknown> | null;
  columns: unknown[] | null;
  owner_user_id: string | null;
  sharing: string;
  created_at: string | null;
  updated_at: string | null;
};

export type CrmFormField = {
  key: string;
  label: string;
  type?: "text" | "email" | "select" | "textarea";
};

export type CrmSettings = {
  contact_enrichment_enabled: boolean;
  settings?: Record<string, unknown> | null;
};

export function listCrmViews(objectType = "contact") {
  return api.get<{ items: CrmViewItem[] }>(
    `/v1/crm/views?object_type=${encodeURIComponent(objectType)}`,
  );
}

export function createCrmView(body: {
  object_type?: string;
  name: string;
  view_type?: string;
  filters?: Record<string, unknown> | null;
  sort?: Record<string, unknown> | null;
  columns?: unknown[] | null;
  sharing?: string;
}) {
  return api.post<CrmViewItem>("/v1/crm/views", body);
}

export function updateCrmView(
  id: string,
  body: {
    name?: string;
    view_type?: string;
    filters?: Record<string, unknown> | null;
    sort?: Record<string, unknown> | null;
    columns?: unknown[] | null;
    sharing?: string;
  },
) {
  return api.patch<CrmViewItem>(
    `/v1/crm/views/${encodeURIComponent(id)}`,
    body,
  );
}

export function deleteCrmView(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/crm/views/${encodeURIComponent(id)}`,
  );
}

export function getContactFormDef() {
  return api.get<{ fields: CrmFormField[] }>("/v1/crm/forms/contact");
}

export function saveContactFormDef(fields: CrmFormField[]) {
  return api.put<{ fields: CrmFormField[] }>("/v1/crm/forms/contact", {
    fields,
  });
}

export function getCrmSettings() {
  return api.get<CrmSettings>("/v1/crm/settings");
}

export function putCrmSettings(body: { contact_enrichment_enabled: boolean }) {
  return api.put<CrmSettings>("/v1/crm/settings", body);
}
