import { api, apiBlob, apiUpload } from "@/lib/api/client";

export type CompanyItem = {
  id: string;
  name: string;
  domain: string | null;
  phone: string | null;
  owner_user_id?: string | null;
  industry?: string | null;
  company_type?: string | null;
  city?: string | null;
  state?: string | null;
  postal_code?: string | null;
  country?: string | null;
  number_of_employees?: string | null;
  lifecycle_status?: string;
  prospecting_recommended?: boolean;
  target_account?: boolean;
  icp_tier?: string | null;
  metadata?: Record<string, unknown> | null;
  soft_deleted_at?: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type CompanyDetail = CompanyItem & {
  owner?: {
    user_id: string;
    email: string;
    full_name: string | null;
  } | null;
  contact_count?: number;
  deal_count?: number;
};

export type ContactItem = {
  id: string;
  full_name: string | null;
  phone_e164: string | null;
  email: string | null;
  company: string | null;
  company_id: string | null;
  lifecycle_status: string;
  lead_status?: string | null;
  job_title?: string | null;
  city?: string | null;
  owner_user_id?: string | null;
  source: string | null;
  notes: string | null;
  metadata?: Record<string, unknown> | null;
  soft_deleted_at?: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type ContactOwner = {
  user_id: string;
  email: string;
  full_name: string | null;
};

export type ContactCompanyLink = {
  company_id: string;
  name: string;
  domain: string | null;
  phone: string | null;
  is_primary: boolean;
  label: string | null;
};

export type ContactDetail = ContactItem & {
  owner: ContactOwner | null;
  companies: ContactCompanyLink[];
  last_contacted_at: string | null;
};

export type TimelineCategory =
  | "note"
  | "email"
  | "call"
  | "task"
  | "meeting"
  | "message"
  | "system";

export type TimelineItem = {
  kind: string;
  id: string;
  activity_type: string;
  category?: TimelineCategory;
  subject: string | null;
  body: string | null;
  occurred_at: string | null;
  source_type?: string | null;
  source_id?: string | null;
  metadata?: Record<string, unknown>;
  editable?: boolean;
};

export type TimelinePage = {
  items: TimelineItem[];
  next_before: string | null;
  counts: Partial<Record<TimelineCategory, number>>;
  total: number;
};

export type ContactConversation = {
  id: string;
  channel: string;
  status: string;
  subject: string | null;
  last_activity_at: string | null;
};

export function listCompanies(
  qOrOpts?:
    | string
    | {
        q?: string;
        lifecycle_status?: string;
        industry?: string;
        owner_user_id?: string;
        unassigned?: boolean;
        recommended_only?: boolean;
        target_only?: boolean;
        deleted_only?: boolean;
        sort?: string;
        sort_dir?: string;
        limit?: number;
        offset?: number;
      },
) {
  const opts =
    typeof qOrOpts === "string" || qOrOpts === undefined
      ? { q: qOrOpts }
      : qOrOpts;
  const params = new URLSearchParams();
  if (opts.q) params.set("q", opts.q);
  if (opts.lifecycle_status)
    params.set("lifecycle_status", opts.lifecycle_status);
  if (opts.industry) params.set("industry", opts.industry);
  if (opts.owner_user_id) params.set("owner_user_id", opts.owner_user_id);
  if (opts.unassigned) params.set("unassigned", "true");
  if (opts.recommended_only) params.set("recommended_only", "true");
  if (opts.target_only) params.set("target_only", "true");
  if (opts.deleted_only) params.set("deleted_only", "true");
  if (opts.sort) params.set("sort", opts.sort);
  if (opts.sort_dir) params.set("sort_dir", opts.sort_dir);
  if (opts.limit) params.set("limit", String(opts.limit));
  if (opts.offset) params.set("offset", String(opts.offset));
  const qs = params.toString() ? `?${params.toString()}` : "";
  return api.get<{ items: CompanyItem[]; total?: number }>(
    `/v1/companies${qs}`,
  );
}

export function createCompany(body: {
  name?: string | null;
  domain?: string | null;
  phone?: string | null;
  owner_user_id?: string | null;
  industry?: string | null;
  company_type?: string | null;
  city?: string | null;
  state?: string | null;
  postal_code?: string | null;
  country?: string | null;
  number_of_employees?: string | null;
  lifecycle_status?: string;
}) {
  return api.post<CompanyItem>("/v1/companies", body);
}

export function restoreCompany(id: string) {
  return api.post<CompanyItem>(
    `/v1/companies/${encodeURIComponent(id)}/restore`,
    {},
  );
}

export function bulkCompanies(body: {
  action:
    | "delete"
    | "restore"
    | "change_lifecycle"
    | "assign"
    | "recommend"
    | "unrecommend"
    | "mark_target"
    | "unmark_target";
  ids: string[];
  lifecycle_status?: string | null;
  owner_user_id?: string | null;
}) {
  return api.post<{ ok: boolean; count: number }>("/v1/companies/bulk", body);
}

export function importCompaniesCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<{
    ok: boolean;
    import_batch_id: string;
    created: number;
    errors: { row: number; error: string }[];
    error_count: number;
  }>("/v1/companies/import", form);
}

export async function exportCompaniesCsv(params?: {
  q?: string;
  lifecycle_status?: string;
  owner_user_id?: string;
  unassigned?: boolean;
  recommended_only?: boolean;
  deleted_only?: boolean;
}): Promise<Blob> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.lifecycle_status)
    qs.set("lifecycle_status", params.lifecycle_status);
  if (params?.owner_user_id) qs.set("owner_user_id", params.owner_user_id);
  if (params?.unassigned) qs.set("unassigned", "true");
  if (params?.recommended_only) qs.set("recommended_only", "true");
  if (params?.deleted_only) qs.set("deleted_only", "true");
  const suffix = qs.toString() ? `?${qs}` : "";
  return apiBlob(`/v1/companies/export${suffix}`);
}

export function listCompanyContacts(id: string) {
  return api.get<{
    items: {
      id: string;
      full_name: string | null;
      email: string | null;
      phone_e164: string | null;
      is_primary: boolean;
      label: string | null;
    }[];
  }>(`/v1/companies/${encodeURIComponent(id)}/contacts`);
}

export function listCompanyDeals(id: string) {
  return api.get<{
    items: {
      id: string;
      name: string;
      amount: number | null;
      currency: string;
      status: string;
      stage_id: string;
    }[];
  }>(`/v1/companies/${encodeURIComponent(id)}/deals`);
}

export function deleteCompany(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/companies/${encodeURIComponent(id)}`,
  );
}

export function listContacts(
  qOrOpts?:
    | string
    | {
        q?: string;
        lifecycle_status?: string;
        lead_status?: string;
        owner_user_id?: string;
        unassigned?: boolean;
        created_after?: string;
        deleted_only?: boolean;
        sort?: string;
        sort_dir?: string;
        limit?: number;
        offset?: number;
      },
) {
  const opts =
    typeof qOrOpts === "string" || qOrOpts === undefined
      ? { q: qOrOpts }
      : qOrOpts;
  const params = new URLSearchParams();
  if (opts.q) params.set("q", opts.q);
  if (opts.lifecycle_status)
    params.set("lifecycle_status", opts.lifecycle_status);
  if (opts.lead_status) params.set("lead_status", opts.lead_status);
  if (opts.owner_user_id) params.set("owner_user_id", opts.owner_user_id);
  if (opts.unassigned) params.set("unassigned", "true");
  if (opts.created_after) params.set("created_after", opts.created_after);
  if (opts.deleted_only) params.set("deleted_only", "true");
  if (opts.sort) params.set("sort", opts.sort);
  if (opts.sort_dir) params.set("sort_dir", opts.sort_dir);
  if (opts.limit) params.set("limit", String(opts.limit));
  if (opts.offset) params.set("offset", String(opts.offset));
  const qs = params.toString() ? `?${params.toString()}` : "";
  return api.get<{ items: ContactItem[]; total?: number }>(`/v1/contacts${qs}`);
}

export function createContact(body: {
  full_name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  phone_e164?: string | null;
  email?: string | null;
  company?: string | null;
  company_id?: string | null;
  lifecycle_status?: string;
  lead_status?: string | null;
  job_title?: string | null;
  city?: string | null;
  owner_user_id?: string | null;
  notes?: string | null;
}) {
  return api.post<ContactItem>("/v1/contacts", body);
}

export function restoreContact(id: string) {
  return api.post<ContactItem>(
    `/v1/contacts/${encodeURIComponent(id)}/restore`,
    {},
  );
}

export function bulkContacts(body: {
  action: "delete" | "restore" | "change_lifecycle" | "assign";
  ids: string[];
  lifecycle_status?: string | null;
  owner_user_id?: string | null;
}) {
  return api.post<{ ok: boolean; count: number }>("/v1/contacts/bulk", body);
}

export function importContactsCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<{
    ok: boolean;
    import_batch_id: string;
    created: number;
    errors: { row: number; error: string }[];
    error_count: number;
  }>("/v1/contacts/import", form);
}

export async function exportContactsCsv(params?: {
  q?: string;
  lifecycle_status?: string;
  owner_user_id?: string;
  unassigned?: boolean;
  deleted_only?: boolean;
}): Promise<Blob> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.lifecycle_status)
    qs.set("lifecycle_status", params.lifecycle_status);
  if (params?.owner_user_id) qs.set("owner_user_id", params.owner_user_id);
  if (params?.unassigned) qs.set("unassigned", "true");
  if (params?.deleted_only) qs.set("deleted_only", "true");
  const suffix = qs.toString() ? `?${qs}` : "";
  return apiBlob(`/v1/contacts/export${suffix}`);
}

export function getContact(id: string) {
  return api.get<ContactDetail>(`/v1/contacts/${encodeURIComponent(id)}`);
}

export type ContactUpdatePayload = Partial<{
  full_name: string | null;
  phone_e164: string | null;
  email: string | null;
  company: string | null;
  company_id: string | null;
  clear_company_id: boolean;
  lifecycle_status: string;
  lead_status: string | null;
  job_title: string | null;
  city: string | null;
  owner_user_id: string | null;
  clear_owner: boolean;
  source: string | null;
  notes: string | null;
  metadata: Record<string, unknown> | null;
}>;

export function updateContact(id: string, body: ContactUpdatePayload) {
  return api.patch<ContactDetail>(
    `/v1/contacts/${encodeURIComponent(id)}`,
    body,
  );
}

export function getCompany(id: string) {
  return api.get<CompanyDetail>(`/v1/companies/${encodeURIComponent(id)}`);
}

export function updateCompany(
  id: string,
  body: Partial<{
    name: string;
    domain: string | null;
    phone: string | null;
    owner_user_id: string | null;
    clear_owner: boolean;
    industry: string | null;
    company_type: string | null;
    city: string | null;
    state: string | null;
    postal_code: string | null;
    country: string | null;
    number_of_employees: string | null;
    lifecycle_status: string;
    prospecting_recommended: boolean;
    target_account: boolean;
    icp_tier: string | null;
    metadata: Record<string, unknown> | null;
  }>,
) {
  return api.patch<CompanyDetail>(
    `/v1/companies/${encodeURIComponent(id)}`,
    body,
  );
}

export function deleteContact(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/contacts/${encodeURIComponent(id)}`,
  );
}

export function getContactTimeline(
  id: string,
  opts: { types?: TimelineCategory[]; before?: string | null; limit?: number } = {},
) {
  return api.get<TimelinePage>(
    `/v1/contacts/${encodeURIComponent(id)}/timeline`,
    {
      query: {
        types: opts.types?.length ? opts.types.join(",") : undefined,
        before: opts.before ?? undefined,
        limit: opts.limit,
      },
    },
  );
}

export type ContactCallMessage = {
  id: string;
  role: string;
  text: string;
  created_at: string | null;
};

export type ContactCallItem = {
  id: string;
  provider_call_id: string;
  direction: string;
  from_e164: string | null;
  to_e164: string | null;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  duration_sec: number | null;
  summary: string | null;
  recording_url: string | null;
  recording_play_url?: string | null;
  messages: ContactCallMessage[];
};

export function listContactCalls(id: string) {
  return api.get<{ items: ContactCallItem[] }>(
    `/v1/contacts/${encodeURIComponent(id)}/calls`,
  );
}

export function listContactConversations(id: string) {
  return api.get<{ items: ContactConversation[] }>(
    `/v1/contacts/${encodeURIComponent(id)}/conversations`,
  );
}

export type ActivityItem = {
  id: string;
  contact_id: string;
  company_id: string | null;
  activity_type: string;
  subject: string | null;
  body: string | null;
  occurred_at: string | null;
  source_type: string | null;
  source_id: string | null;
  metadata: Record<string, unknown>;
  editable: boolean;
  created_at: string | null;
};

const contactPath = (id: string, rest = "") =>
  `/v1/contacts/${encodeURIComponent(id)}${rest}`;

export function createContactActivity(
  id: string,
  body: {
    activity_type?: string;
    subject?: string;
    body?: string;
    occurred_at?: string;
    metadata?: Record<string, unknown>;
  },
) {
  return api.post<ActivityItem>(contactPath(id, "/activities"), body);
}

export function updateContactActivity(
  id: string,
  activityId: string,
  body: Partial<{
    subject: string | null;
    body: string | null;
    occurred_at: string;
    metadata: Record<string, unknown>;
  }>,
) {
  return api.patch<ActivityItem>(
    contactPath(id, `/activities/${encodeURIComponent(activityId)}`),
    body,
  );
}

export function deleteContactActivity(id: string, activityId: string) {
  return api.delete<{ ok: boolean }>(
    contactPath(id, `/activities/${encodeURIComponent(activityId)}`),
  );
}

// --- Tasks ---

export type TaskStatus =
  | "not_started"
  | "in_progress"
  | "waiting"
  | "completed"
  | "deferred"
  /** @deprecated legacy alias — API normalizes to not_started */
  | "open";
export type TaskPriority = "low" | "medium" | "high";
export type TaskType = "todo" | "call" | "email";
export type TaskView =
  | "all"
  | "due_today"
  | "overdue"
  | "upcoming"
  | "completed";

export type TaskAssociation = {
  object_type: "contact" | "company" | "deal" | "lead";
  object_id: string;
  label?: string | null;
};

export type TaskQueueItem = {
  id: string;
  name: string;
  access_type: "private" | "shared";
  created_by_user_id: string | null;
  created_by_name?: string | null;
  member_user_ids: string[];
  created_at: string | null;
  updated_at: string | null;
};

export const TASK_BOARD_STATUSES: {
  id: Exclude<TaskStatus, "open">;
  label: string;
  tone: string;
}[] = [
  { id: "not_started", label: "Not Started", tone: "blue" },
  { id: "in_progress", label: "In Progress", tone: "orange" },
  { id: "waiting", label: "Waiting", tone: "violet" },
  { id: "completed", label: "Completed", tone: "green" },
  { id: "deferred", label: "Deferred", tone: "slate" },
];

export const OPEN_TASK_STATUSES: TaskStatus[] = [
  "not_started",
  "in_progress",
  "waiting",
  "open",
];

export type CrmTaskItem = {
  id: string;
  contact_id: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  title: string;
  body: string | null;
  due_at: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  task_type: TaskType;
  assignee_user_id: string | null;
  assignee_name?: string | null;
  queue_id?: string | null;
  queue_name?: string | null;
  reminder_at?: string | null;
  repeat_interval?: number | null;
  repeat_unit?: string | null;
  repeat_active?: boolean;
  soft_deleted_at?: string | null;
  import_batch_id?: string | null;
  associations?: TaskAssociation[];
  completed_at: string | null;
  overdue: boolean;
  created_at: string | null;
  updated_at: string | null;
};

export function isOpenTaskStatus(status: TaskStatus | string | null | undefined) {
  const s = (status || "").toLowerCase();
  return (
    s === "not_started" ||
    s === "in_progress" ||
    s === "waiting" ||
    s === "open"
  );
}

export function listContactTasks(id: string, status?: TaskStatus | "open") {
  return api.get<{ items: CrmTaskItem[] }>(contactPath(id, "/tasks"), {
    query: { status },
  });
}

export function createContactTask(
  id: string,
  body: {
    title: string;
    body?: string;
    due_at?: string;
    priority?: TaskPriority;
    task_type?: TaskType;
    assignee_user_id?: string;
  },
) {
  return api.post<CrmTaskItem>(contactPath(id, "/tasks"), body);
}

export function updateContactTask(
  id: string,
  taskId: string,
  body: Partial<{
    title: string;
    body: string | null;
    due_at: string;
    clear_due_at: boolean;
    status: TaskStatus;
    priority: TaskPriority;
    task_type: TaskType;
    assignee_user_id: string;
    clear_assignee: boolean;
  }>,
) {
  return api.patch<CrmTaskItem>(
    contactPath(id, `/tasks/${encodeURIComponent(taskId)}`),
    body,
  );
}

export function deleteContactTask(id: string, taskId: string) {
  return api.delete<{ ok: boolean }>(
    contactPath(id, `/tasks/${encodeURIComponent(taskId)}`),
  );
}

export type TaskDuePreset =
  | "any"
  | "today"
  | "tomorrow"
  | "overdue"
  | "next_7_days"
  | "no_due";

export type TaskSortKey =
  | "due_at"
  | "created"
  | "updated"
  | "title"
  | "priority"
  | "status"
  | "task_type"
  | "assignee"
  | "queue"
  | "deleted";

export function listTasks(params?: {
  q?: string;
  view?: TaskView;
  status?: TaskStatus | "open";
  assignee_user_id?: string;
  priority?: TaskPriority;
  task_type?: TaskType;
  contact_id?: string;
  queue_id?: string;
  associated_type?: string;
  associated_id?: string;
  due_preset?: TaskDuePreset;
  due_after?: string;
  due_before?: string;
  include_deleted?: boolean;
  deleted_only?: boolean;
  deleted_since?: string;
  sort?: TaskSortKey;
  sort_dir?: "asc" | "desc";
  limit?: number;
  offset?: number;
}) {
  return api.get<{ items: CrmTaskItem[]; count?: number }>("/v1/tasks", {
    query: params,
  });
}

export function createTask(body: {
  contact_id?: string | null;
  title: string;
  body?: string;
  due_at?: string;
  status?: TaskStatus;
  priority?: TaskPriority;
  task_type?: TaskType;
  assignee_user_id?: string;
  queue_id?: string;
  reminder_at?: string;
  repeat_interval?: number;
  repeat_unit?: string;
  repeat_active?: boolean;
  associations?: { object_type: string; object_id: string }[];
}) {
  return api.post<CrmTaskItem>("/v1/tasks", body);
}

export function getTask(taskId: string, includeDeleted = false) {
  return api.get<CrmTaskItem>(`/v1/tasks/${encodeURIComponent(taskId)}`, {
    query: includeDeleted ? { include_deleted: true } : undefined,
  });
}

export function updateTask(
  taskId: string,
  body: Partial<{
    title: string;
    body: string | null;
    due_at: string;
    clear_due_at: boolean;
    status: TaskStatus;
    priority: TaskPriority;
    task_type: TaskType;
    assignee_user_id: string;
    clear_assignee: boolean;
    contact_id: string;
    clear_contact: boolean;
    queue_id: string;
    clear_queue: boolean;
    reminder_at: string;
    clear_reminder: boolean;
    repeat_interval: number;
    repeat_unit: string;
    repeat_active: boolean;
    associations: { object_type: string; object_id: string }[];
  }>,
) {
  return api.patch<CrmTaskItem>(
    `/v1/tasks/${encodeURIComponent(taskId)}`,
    body,
  );
}

export function deleteTask(taskId: string, hard = false) {
  return api.delete<{ ok: boolean }>(
    `/v1/tasks/${encodeURIComponent(taskId)}${hard ? "?hard=true" : ""}`,
  );
}

export function restoreTask(taskId: string) {
  return api.post<CrmTaskItem>(
    `/v1/tasks/${encodeURIComponent(taskId)}/restore`,
    {},
  );
}

export function bulkTasks(body: {
  task_ids: string[];
  action:
    | "complete"
    | "change_stage"
    | "change_queue"
    | "assign"
    | "delete"
    | "restore";
  status?: TaskStatus;
  queue_id?: string;
  assignee_user_id?: string;
  clear_assignee?: boolean;
  hard?: boolean;
}) {
  return api.post<{ ok: boolean; updated: number }>("/v1/tasks/bulk", body);
}

export function putTaskAssociations(
  taskId: string,
  associations: { object_type: string; object_id: string }[],
) {
  return api.put<CrmTaskItem>(
    `/v1/tasks/${encodeURIComponent(taskId)}/associations`,
    { associations },
  );
}

export function importTasksCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<{
    ok: boolean;
    import_batch_id: string;
    created: number;
    errors: { row: number; error: string }[];
    error_count: number;
  }>("/v1/tasks/import", form);
}

export function listTaskQueues(params?: {
  q?: string;
  created_by_user_id?: string;
  limit?: number;
  offset?: number;
}) {
  return api.get<{ items: TaskQueueItem[]; count?: number }>(
    "/v1/task-queues",
    { query: params },
  );
}

export function createTaskQueue(body: {
  name: string;
  access_type?: "private" | "shared";
  member_user_ids?: string[];
}) {
  return api.post<TaskQueueItem>("/v1/task-queues", body);
}

export function updateTaskQueue(
  id: string,
  body: Partial<{
    name: string;
    access_type: "private" | "shared";
    member_user_ids: string[];
  }>,
) {
  return api.patch<TaskQueueItem>(
    `/v1/task-queues/${encodeURIComponent(id)}`,
    body,
  );
}

export function deleteTaskQueue(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/task-queues/${encodeURIComponent(id)}`,
  );
}

// --- Meetings ---

export type ContactMeeting = {
  id: string;
  title: string;
  description: string | null;
  starts_at: string | null;
  ends_at: string | null;
  status: string;
  contact_id: string | null;
};

export function listContactMeetings(id: string) {
  return api.get<{ items: ContactMeeting[] }>(contactPath(id, "/meetings"));
}

export function createContactMeeting(
  id: string,
  body: {
    title: string;
    description?: string;
    starts_at: string;
    ends_at?: string;
    duration_min?: number;
    outcome?: string;
  },
) {
  return api.post<{ meeting: ContactMeeting; activity_id: string }>(
    contactPath(id, "/meetings"),
    body,
  );
}

// --- Company associations ---

export function listContactCompanies(id: string) {
  return api.get<{ items: ContactCompanyLink[] }>(contactPath(id, "/companies"));
}

export function linkContactCompany(
  id: string,
  body: { company_id: string; is_primary?: boolean; label?: string },
) {
  return api.post<{ items: ContactCompanyLink[] }>(
    contactPath(id, "/companies"),
    body,
  );
}

export function updateContactCompanyLink(
  id: string,
  companyId: string,
  body: { is_primary?: boolean; label?: string | null },
) {
  return api.patch<{ items: ContactCompanyLink[] }>(
    contactPath(id, `/companies/${encodeURIComponent(companyId)}`),
    body,
  );
}

export function unlinkContactCompany(id: string, companyId: string) {
  return api.delete<{ items: ContactCompanyLink[] }>(
    contactPath(id, `/companies/${encodeURIComponent(companyId)}`),
  );
}

// --- Attachments ---

export type ContactAttachment = {
  id: string;
  contact_id: string;
  activity_id: string | null;
  filename: string;
  content_type: string | null;
  size_bytes: number;
  download_url: string;
  created_at: string | null;
};

export function listContactAttachments(id: string) {
  return api.get<{ items: ContactAttachment[] }>(contactPath(id, "/attachments"));
}

export function uploadContactAttachment(
  id: string,
  file: File,
  activityId?: string,
) {
  const form = new FormData();
  form.append("file", file);
  if (activityId) form.append("activity_id", activityId);
  return apiUpload<ContactAttachment>(contactPath(id, "/attachments"), form);
}

export function downloadContactAttachment(attachment: ContactAttachment) {
  return apiBlob(attachment.download_url);
}

export function deleteContactAttachment(id: string, attachmentId: string) {
  return api.delete<{ ok: boolean }>(
    contactPath(id, `/attachments/${encodeURIComponent(attachmentId)}`),
  );
}

// --- AI insights ---

export type InsightPoint = { text: string; sources: string[] };

export type InsightSource = {
  id: string;
  kind: string;
  item_id: string;
  category: TimelineCategory | null;
  label: string;
  occurred_at: string | null;
};

export type ContactInsights = {
  summary_points: InsightPoint[];
  suggested_actions: InsightPoint[];
  recent_interactions: InsightPoint[];
  sentiment: {
    label: "positive" | "neutral" | "negative" | "mixed";
    score: number;
    explanation: string;
  };
  challenges: InsightPoint[];
  positive_feedback: InsightPoint[];
  sources: InsightSource[];
};

export type ContactInsightsResponse = {
  enabled: boolean;
  insights: ContactInsights | null;
  generated_at: string | null;
  model?: string | null;
  source_count?: number;
  stale: boolean;
};

export function getContactInsights(id: string) {
  return api.get<ContactInsightsResponse>(contactPath(id, "/insights"));
}

export function refreshContactInsights(id: string) {
  return api.post<ContactInsightsResponse>(
    contactPath(id, "/insights/refresh"),
    undefined,
    { timeoutMs: 60_000 },
  );
}

export function askContactInsights(id: string, question: string) {
  return api.post<{
    enabled: boolean;
    answer: string | null;
    sources: InsightSource[];
  }>(contactPath(id, "/insights/ask"), { question }, { timeoutMs: 60_000 });
}

// --- Tenant members (owner / assignee pickers) ---

export type TenantMember = {
  user_id: string;
  email: string;
  full_name: string | null;
  status: string;
  membership_role: string;
  roles: string[];
};

export function listTenantMembers(tenantId: string) {
  return api.get<{ items: TenantMember[] }>(
    `/v1/tenants/${encodeURIComponent(tenantId)}/members`,
  );
}
