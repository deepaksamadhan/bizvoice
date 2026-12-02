export const ACTION_TABS = ["HubSpot", "Default", "Connectors Beta"] as const;
export type ActionTab = (typeof ACTION_TABS)[number];

export const ACTION_TYPES = [
  "Generate",
  "Get Data",
  "Utilities",
  "Take Action",
] as const;
export type ActionType = (typeof ACTION_TYPES)[number];

export type CatalogAction = {
  id: string;
  label: string;
  type: ActionType;
  tab: ActionTab;
  approval_required?: boolean;
  beta?: boolean;
};

export const HUBSPOT_ACTIONS: CatalogAction[] = [
  // Generate
  {
    id: "hs-analyze-tags",
    label: "Analyze file and generate tags",
    type: "Generate",
    tab: "HubSpot",
  },
  {
    id: "hs-create-form",
    label: "Create a form",
    type: "Generate",
    tab: "HubSpot",
  },
  {
    id: "hs-create-blog",
    label: "Create blog post",
    type: "Generate",
    tab: "HubSpot",
  },
  {
    id: "hs-create-clips",
    label: "Create video clips",
    type: "Generate",
    tab: "HubSpot",
  },
  {
    id: "hs-alt-title",
    label: "Generate alternative content title",
    type: "Generate",
    tab: "HubSpot",
  },
  // Get Data
  {
    id: "hs-semrush",
    label: "Analyze keyword using SemRush",
    type: "Get Data",
    tab: "HubSpot",
  },
  {
    id: "hs-find-clips",
    label: "Find videos to clip",
    type: "Get Data",
    tab: "HubSpot",
  },
  {
    id: "hs-ecom-kb",
    label: "Get eCommerce knowledge base context",
    type: "Get Data",
    tab: "HubSpot",
  },
  {
    id: "hs-ecom-metrics",
    label: "Get eCommerce metrics",
    type: "Get Data",
    tab: "HubSpot",
  },
  {
    id: "hs-portal-info",
    label: "Get information about a portal",
    type: "Get Data",
    tab: "HubSpot",
  },
  // Take Action
  {
    id: "hs-discover-co",
    label: "Discover companies using firmographic data",
    type: "Take Action",
    tab: "HubSpot",
  },
  {
    id: "hs-form-style",
    label: "Update HubSpot form style",
    type: "Take Action",
    tab: "HubSpot",
  },
];

export const DEFAULT_ACTIONS: CatalogAction[] = [
  {
    id: "def-browse-web",
    label: "Browse the web",
    type: "Utilities",
    tab: "Default",
  },
  {
    id: "def-read-crm",
    label: "Read my HubSpot records",
    type: "Get Data",
    tab: "Default",
  },
  {
    id: "def-write-crm",
    label: "Write to my HubSpot records",
    type: "Take Action",
    tab: "Default",
    approval_required: true,
  },
];

export const CONNECTOR_ACTIONS: CatalogAction[] = [
  {
    id: "conn-gdrive",
    label: "Google Drive",
    type: "Get Data",
    tab: "Connectors Beta",
    beta: true,
  },
  {
    id: "conn-slack",
    label: "Slack",
    type: "Take Action",
    tab: "Connectors Beta",
    beta: true,
  },
  {
    id: "conn-notion",
    label: "Notion",
    type: "Get Data",
    tab: "Connectors Beta",
    beta: true,
  },
  {
    id: "conn-zoom",
    label: "Zoom",
    type: "Utilities",
    tab: "Connectors Beta",
    beta: true,
  },
  {
    id: "conn-dropbox",
    label: "Dropbox",
    type: "Get Data",
    tab: "Connectors Beta",
    beta: true,
  },
  {
    id: "conn-sheets",
    label: "Google Sheets",
    type: "Get Data",
    tab: "Connectors Beta",
    beta: true,
  },
];

export const CONTEXT_TABS = ["Custom", "Default", "Integrations"] as const;
export type ContextTab = (typeof CONTEXT_TABS)[number];

export const DEFAULT_CONTEXT_VAULTS = [
  "Brand Kits",
  "Ideal Customer Profiles",
  "Products and Services",
  "Sales Methodology",
  "Email Personality",
  "Custom Company Context",
] as const;

export const INPUT_TYPES = [
  "Call",
  "Campaign",
  "Company",
  "Contact",
  "Deal",
  "Meeting",
  "Marketing event",
  "Segment",
  "Note",
  "Task",
  "Ticket",
  "User",
  "Custom input",
] as const;
export type InputType = (typeof INPUT_TYPES)[number];

export const RUN_FROM_OPTIONS = [
  "Inbox",
  "Breeze Assistant",
  "Automate",
  "CRM cards",
] as const;

export const ACCESS_OPTIONS = [
  "Owners and super admins can edit and run",
  "Owners and super admins can edit, everyone can run",
  "Everyone can edit and run",
  "Custom team and user access",
] as const;

/** HubSpot inbox status label → backend status values */
export const INBOX_STATUS_FILTERS = [
  { label: "Needs Approval", value: "needs_approval" },
  { label: "Completed", value: "completed" },
  { label: "Running", value: "running" },
  { label: "Failed", value: "failed" },
  { label: "Waiting...", value: "waiting" },
  { label: "Cancelled", value: "cancelled" },
] as const;

export const INBOX_SOURCE_OPTIONS = [
  "Breeze Studio",
  "Automation",
  "Inbox",
  "Test",
] as const;

export const INBOX_OWNER_OPTIONS = [
  "All agent runs",
  "Shared with me",
  "Me",
] as const;

export function inboxStatusLabel(status: string): string {
  const s = status.toLowerCase();
  if (s === "needs_approval") return "Needs Approval";
  if (s === "succeeded" || s === "completed") return "Completed";
  if (s === "running") return "Running";
  if (s === "failed") return "Failed";
  if (s === "queued" || s === "waiting") return "Waiting...";
  if (s === "cancelled") return "Cancelled";
  return status;
}

export function estimatedCredits(ex: {
  tokens_in?: number;
  tokens_out?: number;
  cost_usd?: number | null;
}): string {
  const tokens = (ex.tokens_in ?? 0) + (ex.tokens_out ?? 0);
  if (tokens > 0) return `~${Math.max(1, Math.ceil(tokens / 500))} credits`;
  if (ex.cost_usd != null && ex.cost_usd > 0) {
    return `~${Math.max(1, Math.ceil(ex.cost_usd * 100))} credits`;
  }
  return "—";
}

export function allCatalogActions(): CatalogAction[] {
  return [...HUBSPOT_ACTIONS, ...DEFAULT_ACTIONS, ...CONNECTOR_ACTIONS];
}