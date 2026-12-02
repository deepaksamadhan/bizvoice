import { api } from "@/lib/api/client";

export type SalesSummary = {
  tasks_due_today: number;
  tasks_overdue: number;
  tasks_due_tomorrow?: number;
  tasks_high_priority: number;
  tasks_by_type?: {
    todo: number;
    call: number;
    email: number;
    linkedin: number;
    all: number;
  };
  meetings_today: number;
  activities_today: number;
  deals_open: number;
  deals_missing_amount: number;
  unowned_companies: number;
  unowned_contacts: number;
  guided_actions_count?: number;
  sequences_active_count?: number;
  stalled_deals_count?: number;
  meeting_followups_count?: number;
  upcoming_meetings: {
    id: string;
    title: string;
    starts_at: string | null;
    ends_at: string | null;
    contact_id: string | null;
  }[];
};

export type AttentionItem = {
  kind: string;
  title: string;
  reason: string;
  href: string;
  record_id: string;
};

export type ActivityFeedItem = {
  id: string;
  activity_type: string;
  category: string;
  subject: string | null;
  body: string | null;
  occurred_at: string | null;
  source_type: string | null;
  contact: {
    id: string;
    full_name: string | null;
    email: string | null;
    phone_e164: string | null;
  };
  company_id: string | null;
  metadata?: Record<string, unknown> | null;
};

export type WorkspaceLayout = {
  card_order: string[];
  collapsed_cards: string[];
};

export type GuidedAction = {
  id: string;
  action_type: string;
  title: string;
  reason: string;
  status: string;
  category: string;
  href: string;
  record_type: string | null;
  record_id: string | null;
  expires_at: string | null;
};

export type QueueItem = {
  id: string;
  kind: "task" | "guided" | "sequence";
  title: string;
  task_type: string | null;
  due_at: string | null;
  status?: string;
  href: string;
  action_hint: "email" | "call" | "meeting" | "general";
  contact?: { id: string; name: string | null; email: string | null; phone: string | null } | null;
  company?: { id: string; name: string | null } | null;
};

export type SequenceStep = {
  id?: string;
  position: number;
  step_type: string;
  delay_business_days: number;
  title: string | null;
  body: string | null;
  template_json?: Record<string, unknown> | null;
  pause_until_complete: boolean;
};

export type SequenceListItem = {
  id: string;
  name: string;
  status: string;
  steps?: SequenceStep[];
  steps_count?: number;
  active_enrollments?: number;
  updated_at: string | null;
};

export type SequenceDetail = {
  id: string;
  name: string;
  status: string;
  settings_json?: Record<string, unknown> | null;
  unenroll_on_reply: boolean;
  unenroll_on_meeting: boolean;
  steps: SequenceStep[];
};

export type TargetAccount = {
  id: string;
  name: string;
  domain: string | null;
  owner_user_id: string | null;
  prospecting_recommended: boolean;
  target_account: boolean;
  icp_tier: string | null;
  last_activity_at?: string | null;
  open_deals?: number;
  signals_json?: Record<string, unknown> | null;
};

export type SalesInsights = {
  week_start: string;
  calls_made: number;
  emails_sent: number;
  meetings: number;
  tasks_completed: number;
  activities_total: number;
};

export function getSalesSummary() {
  return api.get<SalesSummary>("/v1/sales/summary");
}

export function getSalesAttention(limit = 20) {
  return api.get<{ items: AttentionItem[]; total: number }>(
    `/v1/sales/attention?limit=${limit}`,
  );
}

export function getWorkspaceLayout() {
  return api.get<WorkspaceLayout>("/v1/sales/workspace/layout");
}

export function patchWorkspaceLayout(body: Partial<WorkspaceLayout>) {
  return api.patch<WorkspaceLayout>("/v1/sales/workspace/layout", body);
}

export function listGuidedActions(params?: {
  status?: string;
  category?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.category) qs.set("category", params.category);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: GuidedAction[]; total: number }>(
    `/v1/sales/guided-actions${suffix}`,
  );
}

export function completeGuidedAction(id: string) {
  return api.post<{ ok: boolean }>(`/v1/sales/guided-actions/${id}/complete`, {});
}

export function dismissGuidedAction(id: string) {
  return api.post<{ ok: boolean }>(`/v1/sales/guided-actions/${id}/dismiss`, {});
}

export function feedbackGuidedAction(
  id: string,
  body: { helpful?: boolean; note?: string },
) {
  return api.post<{ ok: boolean }>(
    `/v1/sales/guided-actions/${id}/feedback`,
    body,
  );
}

export function getSalesQueue(params?: {
  source?: string;
  task_type?: string;
  due?: string;
}) {
  const qs = new URLSearchParams();
  if (params?.source) qs.set("source", params.source);
  if (params?.task_type) qs.set("task_type", params.task_type);
  if (params?.due) qs.set("due", params.due);
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{ items: QueueItem[]; total: number }>(
    `/v1/sales/queue${suffix}`,
  );
}

export function listSequences() {
  return api.get<{ items: SequenceListItem[]; total: number }>(
    "/v1/sequences",
  );
}

export function createSequence(body: {
  name: string;
  steps?: SequenceStep[];
}) {
  return api.post<SequenceDetail>("/v1/sequences", body);
}

export function getSequence(id: string) {
  return api.get<SequenceDetail>(`/v1/sequences/${id}`);
}

export function updateSequence(
  id: string,
  body: Partial<{
    name: string;
    status: string;
    unenroll_on_reply: boolean;
    unenroll_on_meeting: boolean;
    steps: SequenceStep[];
    settings_json: Record<string, unknown>;
  }>,
) {
  return api.patch<SequenceDetail>(`/v1/sequences/${id}`, body);
}

export function deleteSequence(id: string) {
  return api.delete<{ ok: boolean }>(`/v1/sequences/${id}`);
}

export function enrollSequence(
  id: string,
  body: { contact_ids: string[] },
) {
  return api.post<{ enrolled: number }>(`/v1/sequences/${id}/enroll`, body);
}

export function listTargetAccounts() {
  return api.get<{ items: TargetAccount[]; total: number }>(
    "/v1/sales/target-accounts",
  );
}

export function getSalesInsights() {
  return api.get<SalesInsights>("/v1/sales/insights");
}

export function listActivityFeed(params?: {
  q?: string;
  activity_type?: string;
  sequence_enrollment?: string;
  before?: string;
  limit?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.activity_type) qs.set("activity_type", params.activity_type);
  if (params?.sequence_enrollment)
    qs.set("sequence_enrollment", params.sequence_enrollment);
  if (params?.before) qs.set("before", params.before);
  if (params?.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs}` : "";
  return api.get<{
    items: ActivityFeedItem[];
    next_before: string | null;
    total: number;
  }>(`/v1/activity${suffix}`);
}
