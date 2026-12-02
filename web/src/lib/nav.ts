import {
  Activity,
  BarChart3,
  Bookmark,
  Bot,
  Building2,
  CalendarDays,
  CheckSquare,
  Code2,
  ContactRound,
  Database,
  FileText,
  FolderKanban,
  GitBranch,
  Globe2,
  Handshake,
  Headphones,
  Home,
  Inbox,
  Kanban,
  LayoutDashboard,
  Megaphone,
  MessageSquare,
  MessagesSquare,
  MoreHorizontal,
  Phone,
  PhoneCall,
  Plug,
  Receipt,
  RefreshCcw,
  Settings,
  Sparkles,
  Store,
  Ticket,
  UserPlus,
  Users,
  Workflow,
  Wrench,
  type LucideIcon,
} from "lucide-react";

/** Stable id for bookmarks / active matching. */
export type NavItemId = string;

export type NavSecondaryItem = {
  id: NavItemId;
  label: string;
  icon?: LucideIcon;
  /** Present when the tool ships; omit for Coming soon. */
  href?: string;
  activePrefix?: string;
  badge?: string;
};

export type NavHubId =
  | "home"
  | "bookmarks"
  | "crm"
  | "marketing"
  | "content"
  | "sales"
  | "revenue"
  | "service"
  | "data"
  | "automations"
  | "reporting"
  | "breeze"
  | "development"
  | "more";

export type NavHub = {
  id: NavHubId;
  label: string;
  icon: LucideIcon;
  /** Direct navigation (Home). */
  href?: string;
  activePrefix?: string;
  /** Secondary flyout tools. */
  items?: NavSecondaryItem[];
};

export const NAV_BOOKMARKS_KEY = "bizvoice.nav.bookmarks";
export const NAV_EXPANDED_KEY = "bizvoice.nav.expandedHubs";
export const NAV_BOOKMARK_MAX = 10;

/**
 * HubSpot primary hubs (order matches knowledge base guide) with
 * HubSpot secondary labels. BizVoice hrefs mapped where routes exist.
 *
 * Source: https://knowledge.hubspot.com/help-and-resources/a-guide-to-hubspots-navigation
 */
export const APP_NAV_HUBS: NavHub[] = [
  {
    id: "home",
    label: "Home",
    icon: Home,
    href: "/app",
    activePrefix: "/app",
  },
  {
    id: "bookmarks",
    label: "Bookmarks",
    icon: Bookmark,
    items: [], // populated at runtime from pinned ids
  },
  {
    id: "crm",
    label: "CRM",
    icon: Users,
    items: [
      {
        id: "crm.contacts",
        label: "Contacts",
        icon: ContactRound,
        href: "/app/contacts",
      },
      {
        id: "crm.companies",
        label: "Companies",
        icon: Building2,
        href: "/app/companies",
        activePrefix: "/app/companies",
      },
      { id: "crm.deals", label: "Deals", icon: Handshake, href: "/app/deals" },
      {
        id: "crm.tickets",
        label: "Tickets",
        icon: Ticket,
        href: "/app/tickets",
      },
      { id: "crm.lists", label: "Lists", icon: FolderKanban },
      { id: "crm.inbox", label: "Inbox", icon: Inbox, href: "/app/inbox" },
      { id: "crm.orders", label: "Orders", icon: Store },
      { id: "crm.playbooks", label: "Playbooks", icon: FileText },
      { id: "crm.products", label: "Products", icon: Store },
      {
        id: "crm.tasks",
        label: "Tasks",
        icon: CheckSquare,
        href: "/app/tasks",
      },
      { id: "crm.templates", label: "Templates", icon: FileText },
      { id: "crm.snippets", label: "Snippets", icon: FileText },
    ],
  },
  {
    id: "marketing",
    label: "Marketing",
    icon: Megaphone,
    items: [
      {
        id: "mkt.studio",
        label: "Marketing Studio",
        icon: Megaphone,
        href: "/app/marketing",
        activePrefix: "/app/marketing",
      },
      {
        id: "mkt.campaigns",
        label: "Campaigns table",
        icon: Megaphone,
        href: "/app/marketing/campaigns",
        activePrefix: "/app/marketing/campaigns",
      },
      {
        id: "mkt.whatsapp-runs",
        label: "WhatsApp runs",
        icon: MessageSquare,
        href: "/app/campaigns",
      },
      { id: "mkt.email", label: "Marketing email", icon: Inbox },
      { id: "mkt.social", label: "Social", icon: Globe2 },
      { id: "mkt.ads", label: "Ads", icon: Megaphone },
      { id: "mkt.events", label: "Events", icon: CalendarDays },
      { id: "mkt.forms", label: "Forms", icon: FileText },
      { id: "mkt.ctas", label: "CTAs", icon: LayoutDashboard },
      { id: "mkt.sms", label: "SMS", icon: MessageSquare },
      { id: "mkt.buyer-intent", label: "Buyer intent", icon: Activity },
      { id: "mkt.lead-scoring", label: "Lead scoring", icon: BarChart3 },
      {
        id: "mkt.journeys",
        label: "Journeys",
        icon: GitBranch,
        badge: "BETA",
      },
      {
        id: "mkt.analytics",
        label: "Marketing analytics",
        icon: BarChart3,
      },
    ],
  },
  {
    id: "content",
    label: "Content",
    icon: FileText,
    items: [
      {
        id: "cnt.content-agent",
        label: "Content agent",
        icon: Sparkles,
        badge: "BETA",
      },
      { id: "cnt.website-pages", label: "Website pages", icon: Globe2 },
      { id: "cnt.landing-pages", label: "Landing pages", icon: FileText },
      { id: "cnt.blog", label: "Blog", icon: FileText },
      { id: "cnt.podcasts", label: "Podcasts", icon: Phone },
      {
        id: "cnt.case-studies",
        label: "Case studies",
        icon: FileText,
        badge: "BETA",
      },
      { id: "cnt.embeds", label: "Embeds", icon: Code2 },
      { id: "cnt.hubdb", label: "HubDB", icon: Database },
      { id: "cnt.remix", label: "Remix", icon: Sparkles },
      { id: "cnt.seo", label: "SEO", icon: BarChart3 },
      { id: "cnt.memberships", label: "Memberships", icon: Users },
      { id: "cnt.design-manager", label: "Design manager", icon: LayoutDashboard },
      { id: "cnt.files", label: "Files", icon: FolderKanban },
    ],
  },
  {
    id: "sales",
    label: "Sales",
    icon: Handshake,
    items: [
      {
        id: "sales.workspace",
        label: "Sales workspace",
        icon: LayoutDashboard,
        href: "/app/sales",
        activePrefix: "/app/sales",
      },
      {
        id: "sales.target-accounts",
        label: "Target accounts",
        icon: Building2,
        href: "/app/companies",
      },
      { id: "sales.documents", label: "Documents", icon: FileText },
      {
        id: "sales.meetings",
        label: "Meetings scheduler",
        icon: CalendarDays,
        href: "/app/sales/schedule",
      },
      { id: "sales.sequences", label: "Sequences", icon: GitBranch },
      {
        id: "sales.activity",
        label: "Activity feed",
        icon: Activity,
        href: "/app/sales/activity",
      },
      { id: "sales.forecast", label: "Forecast", icon: BarChart3 },
      {
        id: "sales.coaching",
        label: "Coaching playlists",
        icon: FileText,
      },
      { id: "sales.analytics", label: "Sales analytics", icon: BarChart3 },
    ],
  },
  {
    id: "revenue",
    label: "Revenue",
    icon: Receipt,
    items: [
      { id: "rev.overview", label: "Revenue overview", icon: LayoutDashboard },
      { id: "rev.buyer-portal", label: "Buyer portal", icon: Store },
      {
        id: "rev.closing-agent",
        label: "Closing agent",
        icon: Sparkles,
        badge: "BETA",
      },
      { id: "rev.analytics", label: "Revenue analytics", icon: BarChart3 },
      { id: "rev.contracts", label: "Contracts", icon: FileText },
      { id: "rev.invoices", label: "Invoices", icon: Receipt },
      { id: "rev.payments", label: "Payments", icon: Receipt },
      { id: "rev.payment-links", label: "Payment links", icon: Globe2 },
      { id: "rev.quotes", label: "Quotes", icon: FileText },
      { id: "rev.subscriptions", label: "Subscriptions", icon: RefreshCcw },
    ],
  },
  {
    id: "service",
    label: "Service",
    icon: Headphones,
    items: [
      {
        id: "svc.help-desk",
        label: "Help desk",
        icon: Headphones,
        href: "/app/tickets",
      },
      {
        id: "svc.customer-success",
        label: "Customer success",
        icon: Users,
      },
      { id: "svc.customer-agent", label: "Customer agent", icon: Bot },
      {
        id: "svc.chatflows",
        label: "Chatflows",
        icon: MessagesSquare,
        href: "/app/webchat",
      },
      {
        id: "svc.knowledge-base",
        label: "Knowledge base",
        icon: FileText,
        href: "/app/knowledge",
      },
      { id: "svc.customer-portal", label: "Customer portal", icon: Store },
      {
        id: "svc.feedback-surveys",
        label: "Feedback surveys",
        icon: CheckSquare,
      },
      { id: "svc.analytics", label: "Service analytics", icon: BarChart3 },
    ],
  },
  {
    id: "data",
    label: "Data management",
    icon: Database,
    items: [
      {
        id: "data.integration",
        label: "Data integration",
        icon: Plug,
        href: "/app/integrations",
      },
      { id: "data.custom-events", label: "Custom events", icon: Activity },
      {
        id: "data.quality",
        label: "Data quality command center",
        icon: CheckSquare,
      },
      { id: "data.datasets", label: "Datasets", icon: Database },
      { id: "data.model", label: "Data model explorer", icon: GitBranch },
      { id: "data.enrichment", label: "Data enrichment", icon: Sparkles },
    ],
  },
  {
    id: "automations",
    label: "Automations",
    icon: Workflow,
    items: [
      {
        id: "auto.overview",
        label: "Overview",
        icon: GitBranch,
        href: "/app/automation",
        activePrefix: "/app/automation",
      },
      {
        id: "auto.workflows",
        label: "Workflows",
        icon: Workflow,
        href: "/app/workflows",
        activePrefix: "/app/workflows",
      },
      {
        id: "auto.analyze",
        label: "Analyze",
        icon: BarChart3,
        href: "/app/automation/analyze",
      },
      {
        id: "auto.health",
        label: "Health",
        icon: Activity,
        href: "/app/automation/health",
      },
    ],
  },
  {
    id: "reporting",
    label: "Reporting",
    icon: BarChart3,
    items: [
      {
        id: "rpt.dashboards",
        label: "Dashboards",
        icon: LayoutDashboard,
        href: "/app/analytics",
      },
      { id: "rpt.reports", label: "Reports", icon: FileText },
      { id: "rpt.goals", label: "Goals", icon: CheckSquare },
    ],
  },
  {
    id: "breeze",
    label: "Breeze",
    icon: Sparkles,
    items: [
      {
        id: "brz.overview",
        label: "Breeze AI overview",
        icon: Sparkles,
        href: "/app/agent-hub",
        activePrefix: "/app/agent-hub",
      },
      {
        id: "brz.social-agent",
        label: "Social agent",
        icon: Globe2,
        badge: "BETA",
      },
      { id: "brz.customer-agent", label: "Customer agent", icon: Bot },
      {
        id: "brz.content-agent",
        label: "Content agent",
        icon: FileText,
        badge: "BETA",
      },
      {
        id: "brz.agent-hub",
        label: "Agent Hub",
        icon: Sparkles,
        href: "/app/agent-hub",
        activePrefix: "/app/agent-hub",
      },
      {
        id: "brz.agent-inbox",
        label: "Agent Inbox",
        icon: Inbox,
        href: "/app/agent-hub/inbox",
      },
      {
        id: "brz.agent-marketplace",
        label: "Agent Marketplace",
        icon: Store,
        href: "/app/agent-hub/marketplace",
        activePrefix: "/app/agent-hub/marketplace",
      },
      {
        id: "brz.voice-agents",
        label: "Voice Agents",
        icon: Bot,
        href: "/app/agent",
        activePrefix: "/app/agent",
      },
      {
        id: "brz.automation-overview",
        label: "Automation Overview",
        icon: GitBranch,
        href: "/app/automation",
        activePrefix: "/app/automation",
      },
      {
        id: "brz.marketing-studio",
        label: "Marketing Studio",
        icon: FolderKanban,
        href: "/app/marketing",
        activePrefix: "/app/marketing",
      },
    ],
  },
  {
    id: "development",
    label: "Development",
    icon: Code2,
    items: [
      {
        id: "dev.home",
        label: "Development home",
        icon: Code2,
        href: "/app/developers",
      },
    ],
  },
  {
    id: "more",
    label: "More",
    icon: MoreHorizontal,
    items: [
      { id: "more.partners", label: "Partners", icon: Users },
      {
        id: "more.leads",
        label: "Leads",
        icon: UserPlus,
        href: "/app/leads",
      },
      {
        id: "more.pipelines",
        label: "Pipelines",
        icon: Kanban,
        href: "/app/pipelines",
      },
      {
        id: "more.calendar",
        label: "Calendar",
        icon: CalendarDays,
        href: "/app/calendar",
      },
      {
        id: "more.business",
        label: "Business",
        icon: Building2,
        href: "/app/business",
      },
      {
        id: "more.calls",
        label: "Calls",
        icon: PhoneCall,
        href: "/app/voice",
      },
      {
        id: "more.numbers",
        label: "Phone Numbers",
        icon: Phone,
        href: "/app/numbers",
      },
      {
        id: "more.whatsapp",
        label: "WhatsApp",
        icon: MessageSquare,
        href: "/app/whatsapp",
      },
      {
        id: "more.conversations",
        label: "Conversations",
        icon: MessagesSquare,
        href: "/app/conversations",
      },
      { id: "more.tools", label: "Tools", icon: Wrench, href: "/app/tools" },
    ],
  },
];

/** Flatten all secondary items across hubs (excludes runtime Bookmarks). */
export function getAllSecondaryItems(): NavSecondaryItem[] {
  const out: NavSecondaryItem[] = [];
  for (const hub of APP_NAV_HUBS) {
    if (hub.id === "bookmarks" || !hub.items) continue;
    for (const item of hub.items) out.push(item);
  }
  return out;
}

export function findSecondaryItem(id: NavItemId): NavSecondaryItem | undefined {
  return getAllSecondaryItems().find((item) => item.id === id);
}

export function isNavItemActive(
  pathname: string,
  item: Pick<NavSecondaryItem, "href" | "activePrefix">,
): boolean {
  if (!item.href) return false;
  const prefix = item.activePrefix ?? item.href;
  if (item.href === "/app") return pathname === "/app";
  return (
    pathname === item.href ||
    pathname === prefix ||
    pathname.startsWith(`${prefix}/`)
  );
}

export function findActiveHubId(pathname: string): NavHubId | null {
  if (pathname === "/app") return "home";

  let best: { id: NavHubId; len: number } | null = null;
  for (const hub of APP_NAV_HUBS) {
    if (hub.id === "home" || hub.id === "bookmarks") continue;
    for (const item of hub.items ?? []) {
      if (!item.href) continue;
      if (!isNavItemActive(pathname, item)) continue;
      const prefix = item.activePrefix ?? item.href;
      const len = prefix.length;
      if (!best || len > best.len) best = { id: hub.id, len };
    }
  }
  return best?.id ?? null;
}

/** Settings live in TopBar, not the left rail. */
export const SETTINGS_NAV = {
  href: "/app/settings",
  label: "Settings",
  icon: Settings,
  children: [
    { href: "/app/settings", label: "Settings" },
    { href: "/app/settings/voice", label: "Voice Engine" },
    { href: "/app/settings/access", label: "Access" },
    { href: "/app/settings/organization", label: "Organization" },
    { href: "/app/settings/billing", label: "Billing" },
  ],
} as const;

export const QUICK_ACTIONS = [
  {
    href: "/app/sales",
    title: "Sales Workspace",
    description: "Day queue, tasks, deals, and meetings",
    tone: "blue" as const,
  },
  {
    href: "/app/deals",
    title: "Deals",
    description: "Move opportunities across pipeline stages",
    tone: "pink" as const,
  },
  {
    href: "/app/contacts",
    title: "Contacts",
    description: "Directory, timeline, and channel-linked identity",
    tone: "green" as const,
  },
];
