/** HubSpot-style Target Accounts index paths: /views/{view}/{list|board} */

export const TARGET_ACCOUNT_VIEWS = ["all", "recommended", "my"] as const;
export type TargetAccountViewId = (typeof TARGET_ACCOUNT_VIEWS)[number];

export const TARGET_ACCOUNT_VIEW_LABELS: Record<TargetAccountViewId, string> =
  {
    all: "All target accounts",
    recommended: "Recommended",
    my: "My accounts",
  };

export const TARGET_ACCOUNT_LAYOUTS = ["list", "board"] as const;
export type TargetAccountLayoutId =
  (typeof TARGET_ACCOUNT_LAYOUTS)[number];

export function isTargetAccountView(
  value: string,
): value is TargetAccountViewId {
  return (TARGET_ACCOUNT_VIEWS as readonly string[]).includes(value);
}

export function isTargetAccountLayout(
  value: string,
): value is TargetAccountLayoutId {
  return (TARGET_ACCOUNT_LAYOUTS as readonly string[]).includes(value);
}

export const TARGET_ACCOUNTS_ROOT = "/app/sales/target-accounts";

export function targetAccountsViewPath(
  view: TargetAccountViewId = "all",
  layout: TargetAccountLayoutId = "list",
): string {
  return `${TARGET_ACCOUNTS_ROOT}/views/${view}/${layout}`;
}

export function layoutToTargetAccountViewType(
  layout: TargetAccountLayoutId,
): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function targetAccountViewTypeToLayout(
  viewType: "table" | "board",
): TargetAccountLayoutId {
  return viewType === "board" ? "board" : "list";
}

export const TARGET_ACCOUNT_TABLE_COLUMNS = [
  { id: "company", label: "Company", defaultOn: true },
  { id: "owner", label: "Company owner", defaultOn: true },
  { id: "icp", label: "ICP tier", defaultOn: true },
  { id: "open_deals", label: "Open deals", defaultOn: true },
  { id: "signals", label: "Signals", defaultOn: true },
  { id: "flags", label: "Flags", defaultOn: true },
  { id: "last_activity", label: "Last activity", defaultOn: true },
] as const;

export type TargetAccountColumnId =
  (typeof TARGET_ACCOUNT_TABLE_COLUMNS)[number]["id"];