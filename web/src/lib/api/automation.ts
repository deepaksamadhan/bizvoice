import { api } from "@/lib/api/client";
import type { WorkflowDefinition, WorkflowItem, WorkflowVersion } from "@/lib/api/workflows";

export type AutomationSource = {
  id: string;
  label: string;
  count: number;
  href: string;
};

export type AutomationRecommendation = {
  id: string;
  title: string;
  description: string;
  cta: string;
  kind: string;
  template_id?: string;
  href: string;
};

export type AutomationOverview = {
  stats: {
    total: number;
    active: number;
    draft: number;
    issues_total: number;
    unused_total: number;
  };
  sources: AutomationSource[];
  enrollments_by_month: { month: string; count: number }[];
  action_usage: { type: string; count: number }[];
  recommendations: AutomationRecommendation[];
  ai_prompts: { id: string; label: string }[];
  apps: { id: string; name: string; description: string; href: string }[];
  recent_workflows: {
    id: string;
    name: string;
    status: string;
    trigger_type: string;
    updated_at: string | null;
  }[];
};

export type AutomationAnalyze = {
  summary: {
    total_enrollments: number;
    enrollments_last_30_days: number;
    completed: number;
    failed: number;
  };
  enrollments_by_month: { month: string; count: number }[];
  top_workflows: {
    workflow_id: string;
    name: string;
    enrollments: number;
    href: string;
  }[];
  opportunities: {
    id: string;
    title: string;
    description: string;
    href: string;
    cta: string;
  }[];
  filters: {
    compare: string[];
    groups: string[];
    date_range: string[];
  };
};

export type AutomationHealth = {
  summary: { needs_review: number; unused: number };
  needs_review: {
    workflow_id: string;
    name: string;
    error_count: number;
    last_error: string;
    last_occurrence: string | null;
    severity: string;
    href: string;
  }[];
  unused: {
    workflow_id: string;
    name: string;
    status: string;
    reason: string;
    last_run_at: string | null;
    href: string;
  }[];
  reports: { id: string; label: string; count: number }[];
};

export function getAutomationOverview() {
  return api.get<AutomationOverview>("/v1/automation/overview");
}

export function getAutomationAnalyze() {
  return api.get<AutomationAnalyze>("/v1/automation/analyze");
}

export function getAutomationHealth() {
  return api.get<AutomationHealth>("/v1/automation/health");
}

export type ClarifyOption = { id: string; label: string };

export type ClarifyQuestion = {
  id: string;
  prompt: string;
  options: ClarifyOption[];
  allow_free_text?: boolean;
  free_text_placeholder?: string;
};

export type ClarifyAnswer = {
  question_id: string;
  option_id?: string | null;
  free_text?: string | null;
};

export type ProposalStep = { title: string; detail?: string };

export type AutomationProposal = {
  name: string;
  when: string;
  then: string[];
  steps: ProposalStep[];
  notes: string[];
};

export type GenerateAutomationResult = {
  status: "needs_clarification" | "proposal" | "ready";
  analysis?: string | null;
  prompt?: string;
  progress?: { current: number; total: number };
  question?: ClarifyQuestion | null;
  proposal?: AutomationProposal | null;
  summary: {
    name: string;
    trigger_type: string;
    when: string;
    then: string[];
    actions: string[];
    prompt: string;
    clarify_notes?: string[];
  } | null;
  workflow: (WorkflowItem & { href: string; created_in?: string | null }) | null;
  version: WorkflowVersion | null;
};

export function generateAutomation(
  prompt: string,
  opts?: {
    answers?: ClarifyAnswer[];
    skip_remaining?: boolean;
    approve?: boolean;
    refine?: string | null;
  },
) {
  return api.post<GenerateAutomationResult>("/v1/automation/generate", {
    prompt,
    answers: opts?.answers || [],
    skip_remaining: opts?.skip_remaining || false,
    approve: opts?.approve || false,
    refine: opts?.refine || null,
  });
}

export function dismissRecommendation(id: string) {
  return api.post<{ ok: boolean; recommendation_id: string }>(
    `/v1/automation/recommendations/${encodeURIComponent(id)}/dismiss`,
    {},
  );
}

export type { WorkflowDefinition };
