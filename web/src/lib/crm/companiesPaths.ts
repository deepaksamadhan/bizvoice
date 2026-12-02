/** HubSpot-style Companies index paths: /views/{view}/{list|board} */

export const COMPANY_VIEWS = ["all", "my", "recommended"] as const;
export type CompanyViewId = (typeof COMPANY_VIEWS)[number];

export const COMPANY_VIEW_LABELS: Record<CompanyViewId, string> = {
  all: "All companies",
  my: "My companies",
  recommended: "Prospecting Agent companies",
};

export const COMPANY_LAYOUTS = ["list", "board"] as const;
export type CompanyLayoutId = (typeof COMPANY_LAYOUTS)[number];

export type CompaniesSurface = "crm" | "sales";

export function isCompanyView(value: string): value is CompanyViewId {
  return (COMPANY_VIEWS as readonly string[]).includes(value);
}

export function isCompanyLayout(value: string): value is CompanyLayoutId {
  return (COMPANY_LAYOUTS as readonly string[]).includes(value);
}

export function companiesRoot(surface: CompaniesSurface = "crm"): string {
  return surface === "sales" ? "/app/sales/companies" : "/app/companies";
}

export function companiesViewPath(
  view: CompanyViewId = "all",
  layout: CompanyLayoutId = "list",
  opts?: { create?: boolean; surface?: CompaniesSurface },
): string {
  const root = companiesRoot(opts?.surface ?? "crm");
  const base = `${root}/views/${view}/${layout}`;
  if (opts?.create) return `${base}?create=1`;
  return base;
}

export function companyDetailPath(
  id: string,
  surface: CompaniesSurface = "crm",
): string {
  // Detail records stay on the canonical CRM route from either surface
  void surface;
  return `/app/companies/${id}`;
}

export function layoutToViewType(layout: CompanyLayoutId): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function viewTypeToLayout(viewType: "table" | "board"): CompanyLayoutId {
  return viewType === "board" ? "board" : "list";
}

/** Default HubSpot-like columns for the companies table */
export const COMPANY_TABLE_COLUMNS = [
  { id: "name", label: "Company name", defaultOn: true },
  { id: "owner", label: "Company owner", defaultOn: true },
  { id: "created", label: "Create date", defaultOn: true },
  { id: "phone", label: "Phone number", defaultOn: true },
  { id: "last_activity", label: "Last activity date", defaultOn: true },
  { id: "city", label: "City", defaultOn: false },
  { id: "country", label: "Country/Region", defaultOn: false },
  { id: "industry", label: "Industry", defaultOn: false },
  { id: "lifecycle", label: "Lead / lifecycle status", defaultOn: false },
] as const;

export type CompanyColumnId = (typeof COMPANY_TABLE_COLUMNS)[number]["id"];
