import { api } from "@/lib/api/client";

export type ConversationItem = {
  id: string;
  tenant_id: string;
  account_id: string;
  customer_phone: string;
  contact_name: string | null;
  status: string;
  last_message_at: string | null;
};

export type ConversationMessage = {
  id: string;
  direction: string;
  from_phone: string | null;
  to_phone: string | null;
  message_type: string | null;
  body: string | null;
  status: string | null;
  wa_message_id: string | null;
  created_at: string | null;
};

export type ConversationMessagesResponse = {
  conversation: {
    id: string;
    tenant_id: string;
    customer_phone: string;
    contact_name: string | null;
    status: string;
  };
  messages: ConversationMessage[];
};

export type SendTextResult = {
  ok: boolean;
  provider: string;
  tenant_id: string;
  whatsapp_account_id: string;
  credential_source: string;
  conversation_id?: string;
  message_id?: string;
  result: unknown;
};

export function listConversations(limit = 50) {
  return api.get<{ items: ConversationItem[] }>("/v1/conversations", {
    query: { limit },
  });
}

export function getConversationMessages(conversationId: string, limit = 100) {
  return api.get<ConversationMessagesResponse>(
    `/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
    { query: { limit } },
  );
}

export function sendWhatsAppText(to: string, body: string) {
  return api.post<SendTextResult>("/v1/whatsapp/messages", {
    type: "text",
    to,
    body,
  });
}

export function sendWhatsAppTemplate(
  to: string,
  opts?: { templateName?: string; languageCode?: string },
) {
  return api.post<SendTextResult>("/v1/whatsapp/messages", {
    type: "template",
    to,
    template_name: opts?.templateName ?? "hello_world",
    language_code: opts?.languageCode ?? "en_US",
  });
}

export type WhatsAppTemplateItem = {
  id?: string;
  name: string | null;
  language: string | null;
  status: string | null;
  category: string | null;
};

export function listWhatsAppTemplates() {
  return api.get<{ items: WhatsAppTemplateItem[]; whatsapp_business_account_id: string }>(
    "/v1/whatsapp/templates",
  );
}
