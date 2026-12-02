import type { AgentPlan } from "@/lib/api/agentHub";

export type StartingPoint = {
  id: string;
  title: string;
  blurb: string;
  name: string;
  description: string;
  objective: string;
  instructions: string;
  plan: AgentPlan;
};

export const STARTING_POINTS: StartingPoint[] = [
  {
    id: "enrich_companies",
    title: "Enrich company records and fill CRM gaps",
    blurb: "Research companies and fill missing details like industry and domain.",
    name: "Company Enrichment Agent",
    description: "Researches companies and enriches CRM details.",
    objective: "scale_growth",
    instructions: `Role: Company Enrichment Agent

Goal: Research selected companies and enrich their CRM records with verified public company details.

Instructions:
- Read existing CRM company fields first.
- Research official websites and reliable public sources.
- Only propose fills for missing or clearly outdated fields.
- Prefer evidence-backed judgment; never invent unverifiable facts.
- Writing to CRM requires human approval.`,
    plan: {
      starting_point: "enrich_companies",
      inputs: [{ id: "selected_companies", label: "Selected Companies" }],
      context: [
        { id: "crm_records", label: "Read my CRM records" },
        { id: "web", label: "Browse the web" },
      ],
      actions: [
        {
          id: "write_crm",
          label: "Write to my CRM records",
          approval_required: true,
        },
      ],
    },
  },
  {
    id: "deal_risk",
    title: "Assess deal risk and pipeline health",
    blurb: "Flag at-risk deals using stage, amount, and activity signals.",
    name: "Deal Risk Agent",
    description: "Assesses deal risk and pipeline health.",
    objective: "win_deals",
    instructions: `Role: Deal Risk Agent

Goal: Review open deals and highlight risk based on missing amounts, stale activity, and stage progression.

Instructions:
- Read deal and related activity fields from CRM.
- Flag missing amounts and stalled deals.
- Summarize recommended next human actions.
- Do not change deal stage without approval.`,
    plan: {
      starting_point: "deal_risk",
      inputs: [{ id: "selected_deals", label: "Selected Deals" }],
      context: [{ id: "crm_records", label: "Read my CRM records" }],
      actions: [
        {
          id: "create_task",
          label: "Create follow-up tasks",
          approval_required: true,
        },
      ],
    },
  },
  {
    id: "research_outreach",
    title: "Research accounts and draft outreach briefs",
    blurb: "Combine web research with CRM history into outreach briefs.",
    name: "Account Research Agent",
    description: "Researches accounts and drafts outreach briefs.",
    objective: "win_deals",
    instructions: `Role: Account Research Agent

Goal: Research selected accounts and draft concise outreach briefs for sales review.

Instructions:
- Use CRM history plus public web research.
- Produce a short brief with pain points and talking points.
- Keep brand voice professional.
- Outreach sends require approval.`,
    plan: {
      starting_point: "research_outreach",
      inputs: [{ id: "selected_companies", label: "Selected Companies" }],
      context: [
        { id: "crm_records", label: "Read my CRM records" },
        { id: "web", label: "Browse the web" },
      ],
      actions: [
        {
          id: "draft_brief",
          label: "Draft outreach brief",
          approval_required: true,
        },
      ],
    },
  },
];

export function startingPointById(id: string): StartingPoint | undefined {
  return STARTING_POINTS.find((s) => s.id === id);
}
