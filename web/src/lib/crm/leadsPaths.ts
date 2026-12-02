/** HubSpot-style Leads index paths: /views/{view}/{list|board} */

export const LEAD_VIEWS = ["all", "my", "new"] as const;
export type LeadViewId = (typeof LEAD_VIEWS)[number];

export const LEAD_VIEW_LABELS: Record<LeadViewId, string> = {
  all: "All leads",
  my: "My leads",
  new: "New leads",
};

export const LEAD_LAYOUTS = ["list", "board"] as const;
export type LeadLayoutId = (typeof LEAD_LAYOUTS)[number];

export type LeadsSurface = "crm" | "sales";

export function isLeadView(value: string): value is LeadViewId {
  return (LEAD_VIEWS as readonly string[]).includes(value);
}

export function isLeadLayout(value: string): value is LeadLayoutId {
  return (LEAD_LAYOUTS as readonly string[]).includes(value);
}

export function leadsRoot(surface: LeadsSurface = "crm"): string {
  return surface === "sales" ? "/app/sales/leads" : "/app/leads";
}

export function leadsViewPath(
  view: LeadViewId = "all",
  layout: LeadLayoutId = "list",
  opts?: { create?: boolean; surface?: LeadsSurface },
): string {
  const root = leadsRoot(opts?.surface ?? "crm");
  const base = `${root}/views/${view}/${layout}`;
  if (opts?.create) return `${base}?create=1`;
  return base;
}

export function leadDetailPath(id: string, _surface: LeadsSurface = "crm"): string {
  void _surface;
  return `/app/leads/${id}`;
}

export function layoutToLeadViewType(layout: LeadLayoutId): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function leadViewTypeToLayout(
  viewType: "table" | "board",
): LeadLayoutId {
  return viewType === "board" ? "board" : "list";
}

export const LEAD_TABLE_COLUMNS = [
  { id: "title", label: "Lead name", defaultOn: true },
  { id: "status", label: "Lead status", defaultOn: true },
  { id: "source", label: "Source", defaultOn: true },
  { id: "owner", label: "Lead owner", defaultOn: true },
  { id: "company", label: "Company", defaultOn: true },
  { id: "last_activity", label: "Last activity date", defaultOn: true },
  { id: "created", label: "Create date", defaultOn: false },
  { id: "contact", label: "Email / phone", defaultOn: false },
] as const;

export type LeadColumnId = (typeof LEAD_TABLE_COLUMNS)[number]["id"];
