import {
  buildDefaultGraph,
  definitionFromGraph,
  type FlowNodeData,
} from "@/components/workflows/flowModel";
import type { WorkflowAction, WorkflowDefinition } from "@/lib/api/workflows";

export type WorkflowTemplate = {
  id: string;
  name: string;
  description: string;
  trigger_type: string;
  actions: WorkflowAction[];
};

export const WORKFLOW_TEMPLATES: Record<string, WorkflowTemplate> = {
  route_unowned_contacts: {
    id: "route_unowned_contacts",
    name: "Assign unowned contacts",
    description:
      "When a contact is created, create a review task so ownership and follow-up are explicit.",
    trigger_type: "contact.created",
    actions: [
      {
        type: "task.create",
        params: {
          title: "Assign owner — unowned contact",
          body: "Contact enrolled from Agent Hub suggestion.",
        },
      },
      {
        type: "notification.create",
        params: { message: "Unowned contact needs an owner assignment." },
      },
    ],
  },
  route_unowned_companies: {
    id: "route_unowned_companies",
    name: "Assign unowned companies and create follow-up",
    description:
      "When a company is created, create a follow-up task to establish ownership.",
    trigger_type: "company.created",
    actions: [
      {
        type: "task.create",
        params: {
          title: "Assign company owner",
          body: "Company enrolled from Agent Hub suggestion.",
        },
      },
      {
        type: "crm.log_activity",
        params: {
          subject: "Ownership routing suggested",
          activity_type: "note",
        },
      },
    ],
  },
  assign_deal_amounts: {
    id: "assign_deal_amounts",
    name: "Complete missing deal amounts",
    description:
      "When a deal is created, create a focused data-quality task for amount hygiene.",
    trigger_type: "deal.created",
    actions: [
      {
        type: "task.create",
        params: {
          title: "Add deal amount",
          body: "Open deal is missing amount — update for forecast accuracy.",
        },
      },
      {
        type: "notification.create",
        params: { message: "Deal missing amount needs review." },
      },
    ],
  },
  contact_lifecycle_review: {
    id: "contact_lifecycle_review",
    name: "Review missing contact lifecycle",
    description:
      "On contact create, log activity and create a lifecycle review task.",
    trigger_type: "contact.created",
    actions: [
      {
        type: "crm.log_activity",
        params: {
          subject: "Lifecycle review required",
          activity_type: "note",
        },
      },
      {
        type: "task.create",
        params: { title: "Set contact lifecycle stage" },
      },
    ],
  },
  contact_created_task: {
    id: "contact_created_task",
    name: "Create follow-up task when a contact is created",
    description: "Simple starter automation from Agent Hub.",
    trigger_type: "contact.created",
    actions: [
      {
        type: "task.create",
        params: { title: "Follow up with new contact" },
      },
    ],
  },
  deal_stage_notify: {
    id: "deal_stage_notify",
    name: "Log activity when a deal stage changes",
    description: "Keep timelines updated automatically.",
    trigger_type: "deal.stage_changed",
    actions: [
      {
        type: "crm.log_activity",
        params: {
          subject: "Deal stage changed",
          activity_type: "note",
        },
      },
      {
        type: "notification.create",
        params: { message: "Deal stage changed — review next step." },
      },
    ],
  },
  email_opened_nurture: {
    id: "email_opened_nurture",
    name: "Nurture follow-up when email is opened",
    description:
      "Create a task and request approval when a tracked email is opened.",
    trigger_type: "email.opened",
    actions: [
      {
        type: "task.create",
        params: { title: "Nurture follow-up — email opened" },
      },
      {
        type: "approval.request",
        params: {
          title: "Approve nurture follow-up",
          body: "Review the suggested nurture step before continuing.",
        },
      },
    ],
  },
  content_draft_campaign: {
    id: "content_draft_campaign",
    name: "Draft campaign content for review",
    description: "Kick off a content draft path with human approval.",
    trigger_type: "manual",
    actions: [
      {
        type: "log",
        params: { message: "Content draft requested from Campaign/Content agent" },
      },
      {
        type: "approval.request",
        params: {
          title: "Approve generated campaign content",
          body: "Review draft assets before publishing.",
        },
      },
    ],
  },
  reengage_stale_deals: {
    id: "reengage_stale_deals",
    name: "Re-engage deals missing activity dates",
    description:
      "When a deal is updated, create a human follow-up task without changing stage.",
    trigger_type: "deal.updated",
    actions: [
      {
        type: "task.create",
        params: {
          title: "Re-engage deal — missing recent activity",
          body: "Prompt timely human follow-up without changing deal stage.",
        },
      },
      {
        type: "notification.create",
        params: { message: "Stale deal needs attention." },
      },
    ],
  },
  form_submit_notify_team: {
    id: "form_submit_notify_team",
    name: "Tell team members when a form is submitted",
    description:
      "When a contact is created from a form, notify the team and create a follow-up task.",
    trigger_type: "contact.created",
    actions: [
      {
        type: "notification.create",
        params: { message: "New form submission — review the contact." },
      },
      {
        type: "task.create",
        params: { title: "Respond to form submission" },
      },
    ],
  },
  website_engagement_owner: {
    id: "website_engagement_owner",
    name: "Tell contact owners when leads interact with your website",
    description:
      "Notify owners when a tracked email is clicked after a site interaction.",
    trigger_type: "email.clicked",
    actions: [
      {
        type: "notification.create",
        params: { message: "Lead engaged with website content." },
      },
      {
        type: "task.create",
        params: { title: "Reach out after website engagement" },
      },
    ],
  },
  ticket_created_sla: {
    id: "ticket_created_sla",
    name: "Automate ticket follow-up",
    description: "When a ticket is created, log activity and create an SLA task.",
    trigger_type: "ticket.created",
    actions: [
      {
        type: "ticket.add_note",
        params: { body: "Ticket enrolled in automation follow-up." },
      },
      {
        type: "task.create",
        params: { title: "Ticket SLA follow-up" },
      },
    ],
  },
};

export function templateFor(id: string): WorkflowTemplate | null {
  return WORKFLOW_TEMPLATES[id] || null;
}

export function definitionFromTemplate(template: WorkflowTemplate): WorkflowDefinition {
  const g = buildDefaultGraph(template.trigger_type, template.actions, {
    configured: true,
  });
  // Ensure trigger node shows configured label
  g.nodes = g.nodes.map((n) => {
    if (n.id !== "trigger") return n;
    const data = (n.data || {}) as FlowNodeData;
    return {
      ...n,
      data: {
        ...data,
        kind: "trigger",
        triggerConfigured: true,
        triggerType: template.trigger_type,
      },
    };
  });
  return definitionFromGraph(template.trigger_type, g.nodes, g.edges);
}
