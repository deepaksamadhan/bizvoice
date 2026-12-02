import type { HubTab } from "@/components/hub/HubShell";

/** HubSpot live Studio order: Overview | Analyze | Calendar | Manage | Assets */
export const MARKETING_STUDIO_TABS: HubTab[] = [
  {
    href: "/app/marketing",
    label: "Overview",
    exact: true,
    // HubSpot keeps Overview selected on /studio/home/campaigns
    alsoMatch: ["/app/marketing/campaigns"],
  },
  { href: "/app/marketing/analyze", label: "Analyze" },
  { href: "/app/marketing/calendar", label: "Calendar" },
  { href: "/app/marketing/manage", label: "Manage" },
  { href: "/app/marketing/assets", label: "Assets" },
];

/** Deep-link for campaigns manage table (HubSpot /studio/home/campaigns). */
export const CAMPAIGNS_TABLE_HREF = "/app/marketing/campaigns";
