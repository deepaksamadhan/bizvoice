import type { HubTab } from "@/components/hub/HubShell";

export const AGENT_HUB_TABS: HubTab[] = [
  { href: "/app/agent-hub", label: "Overview", exact: true },
  { href: "/app/agent-hub/agents", label: "Agents" },
  { href: "/app/agent-hub/workflows", label: "Workflows" },
  { href: "/app/agent-hub/attention", label: "Needs attention" },
  { href: "/app/agent-hub/context", label: "Context" },
  { href: "/app/agent-hub/inbox", label: "Agent Inbox" },
];
