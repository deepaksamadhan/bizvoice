import { api } from "@/lib/api/client";

export type GoogleStatus = {
  configured: boolean;
  connected: boolean;
  status: string;
  sync: { calendar?: boolean; contacts?: boolean };
  last_synced_at?: string | null;
  email?: string | null;
};

export function getGoogleStatus() {
  return api.get<GoogleStatus>("/v1/integrations/google/status");
}

export function getGoogleAuthUrl(opts?: {
  sync_calendar?: boolean;
  sync_contacts?: boolean;
  return_to?: string;
}) {
  return api.post<{ url: string }>("/v1/integrations/google/auth-url", {
    sync_calendar: opts?.sync_calendar ?? true,
    sync_contacts: opts?.sync_contacts ?? true,
    return_to: opts?.return_to,
  });
}

export function disconnectGoogle() {
  return api.post<{ ok: boolean }>("/v1/integrations/google/disconnect", {});
}

export function syncGoogle(opts?: { calendar?: boolean; contacts?: boolean }) {
  return api.post<{
    ok: boolean;
    contacts_upserted: number;
    calendar_events: number;
  }>("/v1/integrations/google/sync", {
    calendar: opts?.calendar ?? true,
    contacts: opts?.contacts ?? true,
  });
}

export function enrichContact(id: string) {
  return api.post<{
    contact: import("@/lib/api/crm").ContactItem;
    enriched: string[];
  }>(`/v1/contacts/${encodeURIComponent(id)}/enrich`, {});
}
