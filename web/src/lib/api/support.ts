import { api } from "@/lib/api/client";

export type SupportTicket = {
  id: string;
  number: number;
  subject: string;
  description: string | null;
  status: string;
  priority: string;
  source_channel: string | null;
  conversation_id: string | null;
  contact_id: string | null;
  assigned_user_id: string | null;
  created_by_user_id: string | null;
  metadata?: Record<string, unknown> | null;
  resolved_at: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type SupportTicketEvent = {
  id: string;
  ticket_id: string;
  event_type: string;
  body: string | null;
  is_internal: boolean;
  actor_user_id: string | null;
  metadata?: Record<string, unknown> | null;
  created_at: string | null;
};

export function listSupportTickets(params?: {
  status?: string;
  assigned_user_id?: string;
  unassigned?: boolean;
  contact_id?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.assigned_user_id) qs.set("assigned_user_id", params.assigned_user_id);
  if (params?.unassigned) qs.set("unassigned", "true");
  if (params?.contact_id) qs.set("contact_id", params.contact_id);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: SupportTicket[] }>(`/v1/support/tickets${suffix}`);
}

export function getSupportTicket(id: string) {
  return api.get<SupportTicket>(`/v1/support/tickets/${encodeURIComponent(id)}`);
}

export function createSupportTicket(body: {
  subject: string;
  description?: string | null;
  status?: string;
  priority?: string;
  source_channel?: string | null;
  conversation_id?: string | null;
  contact_id?: string | null;
  assigned_user_id?: string | null;
}) {
  return api.post<SupportTicket>("/v1/support/tickets", body);
}

export function updateSupportTicket(
  id: string,
  body: Partial<{
    subject: string;
    description: string | null;
    status: string;
    priority: string;
    assigned_user_id: string | null;
    clear_assigned_user_id: boolean;
    contact_id: string | null;
    clear_contact_id: boolean;
  }>,
) {
  return api.patch<SupportTicket>(
    `/v1/support/tickets/${encodeURIComponent(id)}`,
    body,
  );
}

export function listSupportTicketEvents(id: string) {
  return api.get<{ items: SupportTicketEvent[] }>(
    `/v1/support/tickets/${encodeURIComponent(id)}/events`,
  );
}

export function addSupportTicketNote(id: string, body: string) {
  return api.post<SupportTicketEvent>(
    `/v1/support/tickets/${encodeURIComponent(id)}/notes`,
    { body },
  );
}

export function handoverConversation(
  conversationId: string,
  body: {
    assigned_user_id?: string | null;
    subject?: string | null;
    note?: string | null;
    priority?: string;
  },
) {
  return api.post<{
    ok: boolean;
    ticket: SupportTicket;
    conversation: {
      id: string;
      support_ticket_id?: string | null;
      assigned_user_id?: string | null;
    };
  }>(
    `/v1/platform/conversations/${encodeURIComponent(conversationId)}/handover`,
    body,
  );
}
