import { api } from "@/lib/api/client";

export type UsageSummary = {
  days: number;
  since: string;
  by_type: Record<string, { quantity: number; events: number }>;
  total_events: number;
};

export type SubscriptionItem = {
  id: string;
  tenant_id: string;
  plan_code: string;
  status: string;
  current_period_start: string | null;
  current_period_end: string | null;
  metadata?: Record<string, unknown> | null;
};

export function getUsageSummary(days = 30) {
  return api.get<UsageSummary>(`/v1/usage/summary?days=${days}`);
}

export function getSubscription() {
  return api.get<SubscriptionItem>("/v1/billing/subscription");
}

export function putSubscription(body: { plan_code: string; status?: string }) {
  return api.put<SubscriptionItem>("/v1/billing/subscription", body);
}
