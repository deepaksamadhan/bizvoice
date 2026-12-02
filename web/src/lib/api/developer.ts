import { api } from "@/lib/api/client";

export type WebhookEndpoint = {
  id: string;
  url: string;
  event_types: string[];
  status: string;
  description: string | null;
  has_secret: boolean;
  created_at: string | null;
};

export type WebhookDelivery = {
  id: string;
  endpoint_id: string;
  event_type: string;
  status: string;
  response_status: number | null;
  error: string | null;
  attempts: number;
  created_at: string | null;
};

export type MarketplaceItem = {
  id: string;
  kind: string;
  name: string;
  description: string;
};

export function listWebhookEndpoints() {
  return api.get<{ items: WebhookEndpoint[] }>("/v1/developer/webhooks");
}

export function createWebhookEndpoint(body: {
  url: string;
  event_types: string[];
  secret?: string;
  description?: string;
}) {
  return api.post<WebhookEndpoint>("/v1/developer/webhooks", body);
}

export function deleteWebhookEndpoint(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/developer/webhooks/${encodeURIComponent(id)}`,
  );
}

export function pingWebhookEndpoint(id: string, dryRun = true) {
  return api.post<WebhookDelivery>(
    `/v1/developer/webhooks/${encodeURIComponent(id)}/ping?dry_run=${dryRun}`,
    {},
  );
}

export function listWebhookDeliveries(id: string) {
  return api.get<{ items: WebhookDelivery[] }>(
    `/v1/developer/webhooks/${encodeURIComponent(id)}/deliveries`,
  );
}

export function listMarketplace() {
  return api.get<{ items: MarketplaceItem[] }>("/v1/developer/marketplace");
}
