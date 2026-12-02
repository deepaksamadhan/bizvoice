/** HubSpot-style Deals index paths: /views/{view}/{list|board} */

export const DEAL_VIEWS = ["all", "my", "open"] as const;
export type DealViewId = (typeof DEAL_VIEWS)[number];

export const DEAL_VIEW_LABELS: Record<DealViewId, string> = {
  all: "All deals",
  my: "My deals",
  open: "Open deals",
};

export const DEAL_LAYOUTS = ["list", "board"] as const;
export type DealLayoutId = (typeof DEAL_LAYOUTS)[number];

export type DealsSurface = "crm" | "sales";

export function isDealView(value: string): value is DealViewId {
  return (DEAL_VIEWS as readonly string[]).includes(value);
}

export function isDealLayout(value: string): value is DealLayoutId {
  return (DEAL_LAYOUTS as readonly string[]).includes(value);
}

export function dealsRoot(surface: DealsSurface = "crm"): string {
  return surface === "sales" ? "/app/sales/deals" : "/app/deals";
}

export function dealsViewPath(
  view: DealViewId = "all",
  layout: DealLayoutId = "board",
  opts?: { create?: boolean; surface?: DealsSurface },
): string {
  const root = dealsRoot(opts?.surface ?? "crm");
  const base = `${root}/views/${view}/${layout}`;
  if (opts?.create) return `${base}?create=1`;
  return base;
}

export function dealDetailPath(id: string, _surface: DealsSurface = "crm"): string {
  void _surface;
  return `/app/deals/${id}`;
}

export function layoutToDealViewType(layout: DealLayoutId): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function dealViewTypeToLayout(
  viewType: "table" | "board",
): DealLayoutId {
  return viewType === "board" ? "board" : "list";
}

export const DEAL_TABLE_COLUMNS = [
  { id: "name", label: "Deal name", defaultOn: true },
  { id: "stage", label: "Deal stage", defaultOn: true },
  { id: "amount", label: "Amount", defaultOn: true },
  { id: "close", label: "Close date", defaultOn: true },
  { id: "owner", label: "Deal owner", defaultOn: true },
  { id: "last_activity", label: "Last activity date", defaultOn: true },
  { id: "type", label: "Deal type", defaultOn: false },
  { id: "priority", label: "Priority", defaultOn: false },
  { id: "created", label: "Create date", defaultOn: false },
] as const;

export type DealColumnId = (typeof DEAL_TABLE_COLUMNS)[number]["id"];
