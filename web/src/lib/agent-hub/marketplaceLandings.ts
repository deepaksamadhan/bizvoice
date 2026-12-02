export type MarketplaceLanding = {
  id: string;
  name: string;
  beta?: boolean;
  headline: string;
  bullets: string[];
  creditNote?: string;
  workspaceHref: string;
  workspaceLabel: string;
  settings: { label: string; href: string; blurb: string }[];
  continueLabel: string;
  continueHref: string;
  previewTitle: string;
  previewRows: { label: string; value: string }[];
  introStyle?: "campaign" | "nurture" | "generic";
  nurtureSteps?: { title: string; body: string }[];
};

export const MARKETPLACE_LANDINGS: Record<string, MarketplaceLanding> = {
  campaign: {
    id: "campaign",
    name: "Campaign agent",
    headline: "Build smarter campaigns, tailored to your audience and goals.",
    bullets: [
      "Generate a campaign plan with the right channels, messaging, and assets.",
      "Get recommendations based on your brand, ICP, and past campaign performance.",
    ],
    creditNote: "Uses usage when a campaign plan or assets are generated.",
    workspaceHref: "/app/campaigns",
    workspaceLabel: "Open campaigns",
    settings: [
      {
        label: "Campaign defaults",
        href: "/app/campaigns",
        blurb: "Channels, goals, and default audiences",
      },
      {
        label: "Brand voice",
        href: "/app/agent-hub/context",
        blurb: "Tone and messaging context for generated assets",
      },
    ],
    continueLabel: "Continue with assistant",
    continueHref: "/app/campaigns?create=1",
    previewTitle: "Campaign plan preview",
    previewRows: [
      { label: "Goal", value: "Drive demo bookings this quarter" },
      { label: "Audience", value: "Mid-market accounts in your pipeline" },
      { label: "Channels", value: "Email, landing page, form" },
      { label: "Assets", value: "Sequence + nurture follow-ups" },
      { label: "Angle", value: "Outcome-focused product value" },
    ],
    introStyle: "campaign",
  },
  nurture: {
    id: "nurture",
    name: "Nurture agent",
    beta: true,
    headline: "Smarter personalization that drives stronger engagement.",
    bullets: [
      "Uses CRM data, engagement activity, and company research to understand each contact.",
      "Adapts your email for each contact while keeping brand voice and intent.",
      "Preview personalized emails and keep approval controls before turning it on.",
    ],
    workspaceHref: "/app/sales/activity",
    workspaceLabel: "Open activity feed",
    settings: [
      {
        label: "Personalization settings",
        href: "/app/agent-hub/context",
        blurb: "Choose what context the agent may use",
      },
      {
        label: "Approval inbox",
        href: "/app/agent-hub/inbox",
        blurb: "Review drafts before send",
      },
    ],
    continueLabel: "Get started",
    continueHref: "/app/agent-hub/workflows?template=email_opened_nurture&auto=1",
    previewTitle: "Nurture flow",
    previewRows: [
      { label: "Trigger", value: "Tracked email opened" },
      { label: "Action", value: "Create follow-up task + draft" },
      { label: "Control", value: "Human approval in Agent Inbox" },
    ],
    introStyle: "nurture",
    nurtureSteps: [
      {
        title: "Uses relevant context",
        body: "Nurture agent uses CRM data, engagement activity, and company research to understand each contact.",
      },
      {
        title: "Personalizes each email",
        body: "It adapts your email for each contact while maintaining your brand voice and original intent.",
      },
      {
        title: "Keeps you in control",
        body: "Preview personalized emails, choose what can be personalized, and adjust settings anytime.",
      },
    ],
  },
  content: {
    id: "content",
    name: "Content creation",
    headline: "Draft campaign content and email bodies ready for review.",
    bullets: [
      "Generate first-pass copy grounded in your knowledge sources.",
      "Keep humans in the loop via Agent Inbox approvals.",
    ],
    workspaceHref: "/app/campaigns",
    workspaceLabel: "Open campaigns",
    settings: [
      {
        label: "Knowledge sources",
        href: "/app/agent-hub/context",
        blurb: "Documents and brand context",
      },
    ],
    continueLabel: "Start content workflow",
    continueHref: "/app/agent-hub/workflows?template=content_draft_campaign&auto=1",
    previewTitle: "Content brief",
    previewRows: [
      { label: "Format", value: "Email + landing section" },
      { label: "Tone", value: "From brand voice context" },
    ],
    introStyle: "generic",
  },
  prospecting: {
    id: "prospecting",
    name: "Prospecting agent",
    headline: "Surface recommended companies and draft outreach for approval.",
    bullets: [
      "Score and recommend companies from your CRM signals.",
      "Draft outreach that waits in Agent Inbox before send.",
    ],
    workspaceHref: "/app/companies/views/recommended/list",
    workspaceLabel: "Open recommended companies",
    settings: [
      {
        label: "Prospecting queue",
        href: "/app/companies/views/recommended/list",
        blurb: "Companies flagged as recommended",
      },
    ],
    continueLabel: "Open prospecting workspace",
    continueHref: "/app/companies/views/recommended/list",
    previewTitle: "Prospecting loop",
    previewRows: [
      { label: "Input", value: "Recommended companies" },
      { label: "Output", value: "Outreach draft + task" },
    ],
    introStyle: "generic",
  },
  deal_progression: {
    id: "deal_progression",
    name: "Deal progression",
    headline: "Keep open deals moving with stage and amount hygiene.",
    bullets: [
      "Flag deals missing amounts or stalled stages.",
      "Create review tasks without changing ownership automatically.",
    ],
    workspaceHref: "/app/deals",
    workspaceLabel: "Open deals",
    settings: [
      {
        label: "Pipeline hygiene",
        href: "/app/agent-hub/attention",
        blurb: "Open attention items for deal gaps",
      },
    ],
    continueLabel: "Create deal hygiene workflow",
    continueHref: "/app/agent-hub/workflows?template=assign_deal_amounts&auto=1",
    previewTitle: "Deal progression",
    previewRows: [
      { label: "Trigger", value: "Deal created / updated" },
      { label: "Check", value: "Amount and stage freshness" },
    ],
    introStyle: "generic",
  },
  customer: {
    id: "customer",
    name: "Customer agent",
    headline: "Resolve inbox conversations and tickets with grounded answers.",
    bullets: [
      "Work across inbox and tickets with knowledge grounding.",
      "Escalate to humans when confidence is low.",
    ],
    workspaceHref: "/app/inbox",
    workspaceLabel: "Open inbox",
    settings: [
      { label: "Support inbox", href: "/app/inbox", blurb: "Live conversations" },
      { label: "Tickets", href: "/app/tickets", blurb: "Open support tickets" },
    ],
    continueLabel: "Open customer workspace",
    continueHref: "/app/inbox",
    previewTitle: "Support loop",
    previewRows: [
      { label: "Channels", value: "Inbox + tickets" },
      { label: "Grounding", value: "Knowledge sources" },
    ],
    introStyle: "generic",
  },
  knowledge: {
    id: "knowledge",
    name: "Knowledge base agent",
    headline: "Keep answers fresher with indexed knowledge sources.",
    bullets: [
      "Ground agent replies in documents and URLs you manage.",
      "Track source freshness from Agent Hub Context.",
    ],
    workspaceHref: "/app/knowledge",
    workspaceLabel: "Open knowledge",
    settings: [
      {
        label: "Context vault",
        href: "/app/agent-hub/context",
        blurb: "Sources available to agents",
      },
    ],
    continueLabel: "Manage context",
    continueHref: "/app/agent-hub/context",
    previewTitle: "Knowledge loop",
    previewRows: [
      { label: "Sources", value: "Docs, URLs, FAQs" },
      { label: "Use", value: "RAG for agent replies" },
    ],
    introStyle: "generic",
  },
  data: {
    id: "data",
    name: "Data agent",
    headline: "Catch incomplete CRM records before they block forecasting.",
    bullets: [
      "Monitor ownership and required-field gaps.",
      "Push Issues into Needs attention for resolution.",
    ],
    workspaceHref: "/app/agent-hub/attention",
    workspaceLabel: "Open Needs attention",
    settings: [
      {
        label: "Data quality queue",
        href: "/app/agent-hub/attention?kind=issues",
        blurb: "Open data-quality attention items",
      },
    ],
    continueLabel: "Create ownership routing workflow",
    continueHref: "/app/agent-hub/workflows?template=route_unowned_contacts&auto=1",
    previewTitle: "Data quality",
    previewRows: [
      { label: "Signals", value: "Unowned records, missing fields" },
      { label: "Output", value: "Attention items + workflows" },
    ],
    introStyle: "generic",
  },
  revenue: {
    id: "revenue",
    name: "Revenue agent",
    headline: "Watch pipeline health and deals missing amounts.",
    bullets: [
      "Highlight forecast blockers in open pipeline.",
      "Suggest automations that create review tasks.",
    ],
    workspaceHref: "/app/deals",
    workspaceLabel: "Open pipeline",
    settings: [
      {
        label: "Forecast hygiene",
        href: "/app/agent-hub/attention",
        blurb: "Deals needing amount or activity",
      },
    ],
    continueLabel: "Create revenue hygiene workflow",
    continueHref: "/app/agent-hub/workflows?template=assign_deal_amounts&auto=1",
    previewTitle: "Revenue loop",
    previewRows: [
      { label: "Focus", value: "Open deals missing amount" },
      { label: "Action", value: "Task + notification" },
    ],
    introStyle: "generic",
  },
  aeo: {
    id: "aeo",
    name: "AEO",
    beta: true,
    headline: "Improve your brand's visibility across AI-powered search.",
    bullets: [
      "Track how AI assistants mention your brand versus competitors.",
      "Surface content gaps and recommend pages that improve answer-engine coverage.",
    ],
    creditNote: "Uses usage when visibility scans and recommendations run.",
    workspaceHref: "/app/agent-hub/context",
    workspaceLabel: "Open brand context",
    settings: [
      {
        label: "Brand kit",
        href: "/app/agent-hub/context?section=brand_kit",
        blurb: "Voice and positioning used in AEO recommendations",
      },
      {
        label: "Knowledge vault",
        href: "/app/agent-hub/context?section=knowledge",
        blurb: "Sources AI answers should cite",
      },
    ],
    continueLabel: "Open AEO workspace",
    continueHref: "/app/agent-hub/agents?marketplace=aeo",
    previewTitle: "AEO scan preview",
    previewRows: [
      { label: "Focus", value: "Brand mentions in AI answers" },
      { label: "Competitors", value: "Tracked rivals in your category" },
      { label: "Output", value: "Visibility score + content gaps" },
    ],
    introStyle: "generic",
  },
};

export function landingFor(id: string): MarketplaceLanding | null {
  return MARKETPLACE_LANDINGS[id] || null;
}

export function marketplaceLandingHref(id: string): string {
  return `/app/agent-hub/marketplace/${encodeURIComponent(id)}`;
}
