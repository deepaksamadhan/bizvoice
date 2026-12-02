"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { CheckSquare, StickyNote } from "lucide-react";
import {
  AssociationCard,
  CreateTaskDrawer,
  EMPTY_TASK_DRAFT,
  RecordActivityFeed,
  RecordDetailShell,
  RecordProfileCard,
  duePresetIso,
  type ActivityFeedItem,
  type TaskDraft,
} from "@/components/crm";
import { ApiError } from "@/lib/api/client";
import {
  createContactActivity,
  getContact,
  getContactTimeline,
  listCompanies,
  listTenantMembers,
  type CompanyItem,
  type ContactItem,
  type TenantMember,
} from "@/lib/api/crm";
import {
  getDeal,
  getLead,
  listPipelines,
  moveDealStage,
  updateDeal,
  type DealItem,
  type LeadDetail,
  type PipelineItem,
} from "@/lib/api/sales";
import { listSupportTickets, type SupportTicket } from "@/lib/api/support";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function DealDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const [deal, setDeal] = useState<DealItem | null>(null);
  const [pipelines, setPipelines] = useState<PipelineItem[]>([]);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [contact, setContact] = useState<ContactItem | null>(null);
  const [company, setCompany] = useState<CompanyItem | null>(null);
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [timeline, setTimeline] = useState<ActivityFeedItem[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [amount, setAmount] = useState("");
  const [closeDate, setCloseDate] = useState("");
  const [taskOpen, setTaskOpen] = useState(false);
  const [taskDraft, setTaskDraft] = useState<TaskDraft>(EMPTY_TASK_DRAFT);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [d, pipes, cos, mem] = await Promise.all([
        getDeal(id),
        listPipelines(),
        listCompanies(),
        tenantId
          ? listTenantMembers(tenantId).catch(() => ({ items: [] as TenantMember[] }))
          : Promise.resolve({ items: [] as TenantMember[] }),
      ]);
      setDeal(d);
      setPipelines(pipes.items ?? []);
      setMembers(mem.items ?? []);
      setAmount(d.amount != null ? String(d.amount) : "");
      setCloseDate(d.expected_close_date || "");
      const co =
        (cos.items ?? []).find((c) => c.id === d.company_id) ?? null;
      setCompany(co);

      let contactRow: ContactItem | null = null;
      if (d.contact_id) {
        contactRow = await getContact(d.contact_id).catch(() => null);
        setContact(contactRow);
        const [tl, ticketBody] = await Promise.all([
          getContactTimeline(d.contact_id).catch(() => ({
            items: [] as ActivityFeedItem[],
          })),
          listSupportTickets({ contact_id: d.contact_id }).catch(() => ({
            items: [] as SupportTicket[],
          })),
        ]);
        setTimeline(
          (tl.items ?? []).map((item) => ({
            id: item.id,
            kind: item.kind,
            activity_type: item.activity_type,
            subject: item.subject,
            body: item.body,
            occurred_at: item.occurred_at,
          })),
        );
        setTickets(ticketBody.items ?? []);
      } else {
        setContact(null);
        setTimeline([]);
        setTickets([]);
      }

      if (d.lead_id) {
        const ld = await getLead(d.lead_id).catch(() => null);
        setLead(ld);
      } else {
        setLead(null);
      }
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load deal"));
    }
  }, [id, tenantId]);

  useEffect(() => {
    if (!ready || !tenantId || !id) return;
    void load();
  }, [ready, tenantId, id, load]);

  const pipeline = useMemo(
    () => pipelines.find((p) => p.id === deal?.pipeline_id) ?? null,
    [pipelines, deal?.pipeline_id],
  );
  const stages = useMemo(
    () => [...(pipeline?.stages ?? [])].sort((a, b) => a.position - b.position),
    [pipeline],
  );
  const stageName =
    stages.find((s) => s.id === deal?.stage_id)?.name || deal?.status || "—";

  async function onMoveStage(stage_id: string) {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await moveDealStage(id, stage_id);
      setDeal(updated);
    } catch (err) {
      setError(errMessage(err, "Move stage failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onSaveAmount() {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await updateDeal(id, {
        amount: amount.trim() ? Number(amount) : null,
      });
      setDeal(updated);
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function patchDeal(
    body: Parameters<typeof updateDeal>[1],
  ): Promise<void> {
    if (!id) return;
    setBusy(true);
    try {
      const updated = await updateDeal(id, body);
      setDeal(updated);
      if ("expected_close_date" in body) {
        setCloseDate(updated.expected_close_date || "");
      }
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAddNote(text: string) {
    if (!deal?.contact_id) {
      setError("Link a contact to log notes on this deal.");
      return;
    }
    setBusy(true);
    try {
      await createContactActivity(deal.contact_id, {
        activity_type: "note",
        subject: `Deal note · ${deal.name}`,
        body: text,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not add note"));
    } finally {
      setBusy(false);
    }
  }

  if (!deal && !error) {
    return <p className="text-sm text-text-muted">Loading…</p>;
  }
  if (!deal) {
    return (
      <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        {error || "Deal not found"}
      </p>
    );
  }

  return (
    <div className="space-y-4 pb-8">
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <RecordDetailShell
        profile={
          <RecordProfileCard
            backHref="/app/deals"
            backLabel="Deals"
            title={deal.name}
            subtitle={pipeline ? `${pipeline.name} · ${stageName}` : stageName}
            statusLabel={deal.status}
            statusTone="info"
            actions={[
              {
                id: "note",
                label: "Note",
                icon: <StickyNote className="h-3.5 w-3.5" />,
                disabled: !deal.contact_id,
                onClick: () => undefined,
              },
              {
                id: "task",
                label: "Task",
                icon: <CheckSquare className="h-3.5 w-3.5" />,
                onClick: () => {
                  const associations = [
                    {
                      object_type: "deal" as const,
                      object_id: deal.id,
                      label: deal.name,
                    },
                    ...(deal.contact_id
                      ? [
                          {
                            object_type: "contact" as const,
                            object_id: deal.contact_id,
                            label:
                              contact?.full_name ||
                              contact?.email ||
                              deal.contact_id,
                          },
                        ]
                      : []),
                  ];
                  setTaskDraft({
                    ...EMPTY_TASK_DRAFT,
                    due_at: (() => {
                      const d = new Date(duePresetIso("business3"));
                      const pad = (n: number) => String(n).padStart(2, "0");
                      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
                    })(),
                    associations,
                  });
                  setTaskOpen(true);
                },
              },
            ]}
            properties={[
              {
                label: "Owner",
                value: (
                  <select
                    className="w-full rounded-lg border border-line bg-white px-2 py-1 text-xs font-semibold"
                    value={deal.owner_user_id || ""}
                    disabled={busy}
                    onChange={(e) => {
                      const v = e.target.value;
                      void patchDeal(
                        v
                          ? { owner_user_id: v }
                          : { clear_owner_user_id: true },
                      );
                    }}
                  >
                    <option value="">Unassigned</option>
                    {members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.full_name || m.email}
                      </option>
                    ))}
                  </select>
                ),
              },
              {
                label: "Amount",
                value: (
                  <div className="flex gap-1">
                    <input
                      className="h-8 w-full rounded-lg border border-line px-2 text-xs font-semibold"
                      value={amount}
                      onChange={(e) => setAmount(e.target.value)}
                      onBlur={() => void onSaveAmount()}
                      placeholder="0"
                    />
                    <span className="self-center text-xs text-text-soft">
                      {deal.currency}
                    </span>
                  </div>
                ),
              },
              {
                label: "Stage",
                value: (
                  <select
                    className="w-full rounded-lg border border-line bg-white px-2 py-1 text-xs font-semibold"
                    value={deal.stage_id}
                    disabled={busy}
                    onChange={(e) => void onMoveStage(e.target.value)}
                  >
                    {stages.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                        {s.probability != null ? ` (${s.probability}%)` : ""}
                      </option>
                    ))}
                  </select>
                ),
              },
              {
                label: "Close date",
                value: (
                  <input
                    type="date"
                    className="h-8 w-full rounded-lg border border-line px-2 text-xs font-semibold"
                    value={closeDate}
                    disabled={busy}
                    onChange={(e) => setCloseDate(e.target.value)}
                    onBlur={() => {
                      if (closeDate === (deal.expected_close_date || "")) return;
                      void patchDeal(
                        closeDate
                          ? { expected_close_date: closeDate }
                          : { clear_expected_close_date: true },
                      );
                    }}
                  />
                ),
              },
              {
                label: "Deal type",
                value: (
                  <select
                    className="w-full rounded-lg border border-line bg-white px-2 py-1 text-xs font-semibold"
                    value={deal.deal_type || ""}
                    disabled={busy}
                    onChange={(e) =>
                      void patchDeal({ deal_type: e.target.value || null })
                    }
                  >
                    <option value="">—</option>
                    <option value="newbusiness">New business</option>
                    <option value="existingbusiness">Existing business</option>
                  </select>
                ),
              },
              {
                label: "Priority",
                value: (
                  <select
                    className="w-full rounded-lg border border-line bg-white px-2 py-1 text-xs font-semibold"
                    value={deal.priority || ""}
                    disabled={busy}
                    onChange={(e) =>
                      void patchDeal({ priority: e.target.value || null })
                    }
                  >
                    <option value="">—</option>
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                ),
              },
              {
                label: "Contact",
                value: contact?.full_name || contact?.email || "—",
              },
              {
                label: "Company",
                value: company?.name || "—",
              },
            ]}
          />
        }
        activity={
          <RecordActivityFeed
            items={timeline}
            onAddNote={deal.contact_id ? onAddNote : undefined}
            noteBusy={busy}
            emptyLabel={
              deal.contact_id
                ? "No activity yet for the linked contact."
                : "Associate a contact to see and log activity."
            }
          />
        }
        associations={
          <>
            <AssociationCard
              title="Contacts"
              items={
                contact
                  ? [
                      {
                        id: contact.id,
                        title: contact.full_name || contact.email || "Contact",
                        subtitle: contact.email || contact.phone_e164,
                        href: `/app/contacts/${contact.id}`,
                        badge: "Primary",
                      },
                    ]
                  : []
              }
              emptyLabel="No contact associated."
              onAdd={() => router.push("/app/contacts")}
            />
            <AssociationCard
              title="Companies"
              items={
                company
                  ? [
                      {
                        id: company.id,
                        title: company.name,
                        subtitle: company.domain,
                        badge: "Primary",
                        href: "/app/companies",
                      },
                    ]
                  : []
              }
              emptyLabel="No company associated."
            />
            <AssociationCard
              title="Leads"
              items={
                lead
                  ? [
                      {
                        id: lead.id,
                        title: lead.title,
                        subtitle: lead.status,
                        href: `/app/leads/${lead.id}`,
                      },
                    ]
                  : []
              }
              emptyLabel="No lead associated."
            />
            <AssociationCard
              title="Tickets"
              items={tickets.map((t) => ({
                id: t.id,
                title: t.subject,
                subtitle: `#${t.number} · ${t.status}`,
                href: `/app/tickets/${t.id}`,
              }))}
              emptyLabel="No tickets for the linked contact."
              defaultOpen={false}
            />
          </>
        }
      />

      <CreateTaskDrawer
        open={taskOpen}
        draft={taskDraft}
        onDraftChange={setTaskDraft}
        tenantId={tenantId}
        onClose={() => setTaskOpen(false)}
        onError={(msg) => setError(msg)}
        onSaved={() => {
          setTaskOpen(false);
          setTaskDraft(EMPTY_TASK_DRAFT);
        }}
      />
    </div>
  );
}
