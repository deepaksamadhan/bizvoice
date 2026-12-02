import { api } from "@/lib/api/client";

export type PlatformConversation = {
  id: string;
  channel: string;
  status: string;
  subject: string | null;
  assigned_agent_id: string | null;
  assigned_user_id: string | null;
  contact_id: string | null;
  support_ticket_id?: string | null;
  last_activity_at: string | null;
  created_at: string | null;
  metadata?: Record<string, unknown> | null;
  channel_refs?: {
    channel: string;
    external_type: string;
    external_id: string;
  }[];
  participants?: {
    role: string;
    display_name: string | null;
    external_id: string | null;
  }[];
};

export type PlatformMessage = {
  id: string;
  direction: string;
  sender_role: string;
  body: string | null;
  content_type: string;
  created_at: string | null;
};

export function listPlatformConversations(params?: {
  channel?: string;
  status?: string;
  assigned_user_id?: string;
  unassigned?: boolean;
}) {
  const qs = new URLSearchParams();
  if (params?.channel) qs.set("channel", params.channel);
  if (params?.status) qs.set("status", params.status);
  if (params?.assigned_user_id) qs.set("assigned_user_id", params.assigned_user_id);
  if (params?.unassigned) qs.set("unassigned", "true");
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: PlatformConversation[] }>(
    `/v1/platform/conversations${suffix}`,
  );
}

export function getPlatformConversation(id: string) {
  return api.get<PlatformConversation>(
    `/v1/platform/conversations/${encodeURIComponent(id)}`,
  );
}

export function listPlatformMessages(id: string) {
  return api.get<{ items: PlatformMessage[] }>(
    `/v1/platform/conversations/${encodeURIComponent(id)}/messages`,
  );
}

export function patchPlatformConversation(
  id: string,
  body: {
    status?: string;
    subject?: string | null;
    assigned_user_id?: string | null;
    clear_assigned_user_id?: boolean;
  },
) {
  return api.patch<PlatformConversation>(
    `/v1/platform/conversations/${encodeURIComponent(id)}`,
    body,
  );
}

export function replyPlatformConversation(id: string, body: string) {
  return api.post<{ ok: boolean; channel: string }>(
    `/v1/platform/conversations/${encodeURIComponent(id)}/reply`,
    { body },
  );
}

export function handoverPlatformConversation(
  id: string,
  body: {
    assigned_user_id?: string | null;
    subject?: string | null;
    note?: string | null;
    priority?: string;
  },
) {
  return api.post<{
    ok: boolean;
    ticket: { id: string; number: number; subject: string };
    conversation: PlatformConversation;
  }>(`/v1/platform/conversations/${encodeURIComponent(id)}/handover`, body);
}
