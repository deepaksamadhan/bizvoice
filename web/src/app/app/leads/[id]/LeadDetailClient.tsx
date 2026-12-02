"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AssociationCard,
  CreateTaskDrawer,
  EMPTY_TASK_DRAFT,
  KeyInfoCard,
  RecordCallsPanel,
  RecordDetailShell,
  RecordHeaderCard,
  RecordQuickActions,
  RecordTabs,
  SlideOver,
  duePresetIso,
  type KeyField,
  type TaskDraft,
} from "@/components/crm";
import { StatusPill } from "@/components/StatusPill";
import { createContactActivity } from "@/lib/api/crm";
import {
  createDeal,
  getLead,
  listDeals,
  updateLead,
  type DealItem,
  type LeadDetail,
} from "@/lib/api/sales";
import { listSupportTickets, type SupportTicket } from "@/lib/api/support";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  errMessage,
  formatWhen,
  initials,
  labelize,
} from "@/lib/crm/format";
import { useOutboundDial } from "@/lib/crm/useOutboundDial";

function fieldValue(
  lead: LeadDetail,
  key: keyof LeadDetail["details"],
): string | null {
  const fromDetails = lead.details?.[key] as string | null | undefined;
  if (fromDetails?.trim()) return fromDetails.trim();
  if (key === "full_name") return lead.contact?.full_name?.trim() || null;
  if (key === "mobile") return lead.contact?.phone_e164?.trim() || null;
  if (key === "email") return lead.contact?.email?.trim() || null;
  return null;
}

const DETAIL_FIELDS: Array<{ key: keyof LeadDetail["details"]; label: string }> = [
  { key: "scheme_details", label: "Scheme" },
  { key: "sector", label: "Sector" },
  { key: "industry", label: "Industry" },
  { key: "age", label: "Age" },
  { key: "city", label: "City" },
  { key: "state", label: "State" },
  { key: "country", label: "Country" },
  { key: "pincode", label: "Pincode" },
  { key: "notes", label: "Notes" },
];

function formatMoney(amount: number | null | undefined, currency = "USD"): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 4,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(4)}`;
  }
}

function formatCallTotal(cost: LeadDetail["calls"][number]["cost"]): string | null {
  if (!cost?.available) return null;
  if (cost.total?.amount != null && cost.total.currency && cost.total.currency !== "MIXED") {
    return formatMoney(cost.total.amount, cost.total.currency);
  }
  const parts = Object.entries(cost.total?.by_currency ?? {});
  if (!parts.length) return null;
  return parts.map(([cur, amt]) => formatMoney(amt, cur)).join(" + ");
}

function aiCostLabel(provider?: string | null): string {
  const p = (provider || "").toLowerCase();
  if (p.includes("sarvam") || p.includes("deepseek") || p.includes("voxtral")) return "Sarvam";
  if (p === "openai" || p.startsWith("openai")) return "OpenAI";
  return provider || "AI";
}

type LeftTab = "calls" | "activity";

export default function LeadDetailPage() {
  const id = useParams<{ id: string }>()?.id;
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const dialer = useOutboundDial();
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [leftTab, setLeftTab] = useState<LeftTab>("calls");
  const [error, setError] = useState<string | null>(null);
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [dealOpen, setDealOpen] = useState(false);
  const [dealName, setDealName] = useState("");
  const [busy, setBusy] = useState(false);
  const [noteText, setNoteText] = useState("");
  const [taskOpen, setTaskOpen] = useState(false);
  const [taskDraft, setTaskDraft] = useState<TaskDraft>(EMPTY_TASK_DRAFT);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const data = await getLead(id);
      setLead(data);
      setSelectedCallId((prev) => {
        if (prev && data.calls.some((c) => c.id === prev)) return prev;
        const withRec = data.calls.find((c) => c.recording_play_url || c.recording_url);
        return withRec?.id || data.calls[0]?.id || null;
      });
      const contactId = data.contact_id;
      const [dealBody, ticketBody] = await Promise.all([
        listDeals(contactId ? { contact_id: contactId } : { lead_id: id }).catch(() => ({
          items: [] as DealItem[],
        })),
        contactId
          ? listSupportTickets({ contact_id: contactId }).catch(() => ({
              items: [] as SupportTicket[],
            }))
          : Promise.resolve({ items: [] as SupportTicket[] }),
      ]);
      setDeals(dealBody.items ?? []);
      setTickets(ticketBody.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load lead"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId || !id) return;
    void load();
  }, [ready, tenantId, id, load]);

  const displayName = useMemo(() => {
    if (!lead) return "Lead";
    return fieldValue(lead, "full_name") || lead.contact?.full_name || lead.title || "Lead";
  }, [lead]);

  const phone = lead ? fieldValue(lead, "mobile") : null;
  const email = lead ? fieldValue(lead, "email") : null;

  const location = useMemo(() => {
    if (!lead) return null;
    const vals = (["city", "state", "country", "pincode"] as const)
      .map((k) => fieldValue(lead, k))
      .filter(Boolean) as string[];
    return vals.length ? vals.join(", ") : null;
  }, [lead]);

  const filledDetails = useMemo(() => {
    if (!lead) return [];
    return DETAIL_FIELDS.map(({ key, label }) => ({
      key,
      label,
      value: fieldValue(lead, key),
    })).filter((f) => f.value);
  }, [lead]);

  async function onCallLead() {
    if (!lead || !phone) return;
    setLeftTab("calls");
    await dialer.dial(phone, {
      purpose: "lead_callback",
      metadata: {
        lead_id: lead.id,
        contact_id: lead.contact_id,
        source: "lead_detail",
      },
      onUpdate: async (callId) => {
        if (callId) setSelectedCallId(callId);
        await load();
      },
    });
  }

  async function onStatus(status: string) {
    if (!id) return;
    setBusy(true);
    try {
      await updateLead(id, { status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAddNote() {
    if (!lead?.contact_id || !noteText.trim()) return;
    setBusy(true);
    try {
      await createContactActivity(lead.contact_id, {
        activity_type: "note",
        subject: "Note",
        body: noteText.trim(),
      });
      setNoteText("");
      setLeftTab("activity");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not add note"));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateDeal() {
    if (!id || !dealName.trim()) return;
    setBusy(true);
    try {
      const created = await createDeal({
        name: dealName.trim(),
        lead_id: id,
        contact_id: lead?.contact_id || null,
        company_id: lead?.company_id || null,
      });
      setDealOpen(false);
      setDealName("");
      router.push(`/app/deals/${created.id}`);
    } catch (err) {
      setError(errMessage(err, "Create deal failed"));
    } finally {
      setBusy(false);
    }
  }

  if (!lead) {
    return error ? (
      <p className="rounded-[6px] border border-alert/30 bg-alert-soft px-4 py-3 text-sm text-alert">
        {error}
      </p>
    ) : (
      <p className="text-sm text-text-muted">Loading lead…</p>
    );
  }

  const keyFields: KeyField[] = [
    { key: "owner", label: "Owner", type: "readonly", value: "No owner" },
    { key: "phone", label: "Phone", type: "readonly", value: phone },
    { key: "email", label: "Email", type: "readonly", value: email },
    { key: "location", label: "Location", type: "readonly", value: location },
    { key: "source", label: "Source", type: "readonly", value: lead.source },
    {
      key: "status",
      label: "Status",
      type: "select",
      value: lead.status,
      clearable: false,
      options: ["new", "qualified", "converted", "disqualified"].map((s) => ({
        value: s,
        label: labelize(s),
      })),
      onSave: async (v) => {
        if (v) await onStatus(v);
      },
    },
    ...filledDetails
      .filter((f) => !["city", "state", "country", "pincode", "notes"].includes(f.key))
      .slice(0, 6)
      .map((f) => ({
        key: f.key,
        label: f.label,
        type: "readonly" as const,
        value: f.value,
        defaultHidden: true,
      })),
  ];

  const banner = error || dialer.error;

  return (
    <div className="space-y-4 pb-8">
      {banner ? (
        <p className="rounded-[6px] border border-alert/30 bg-alert-soft px-4 py-3 text-sm text-alert">
          {banner}
        </p>
      ) : null}
      {dialer.notice ? (
        <p className="rounded-[6px] border border-green/30 bg-green-soft px-4 py-3 text-sm text-text">
          {dialer.notice}{" "}
          <Link href="/app/voice" className="text-primary underline">
            Open live calls
          </Link>
        </p>
      ) : null}

      <RecordDetailShell
        profile={
          <>
            <RecordHeaderCard
              backHref="/app/leads"
              backLabel="Leads"
              title={displayName}
              subtitle={
                lead.title !== displayName ? lead.title : lead.company?.name || null
              }
              email={email}
              avatarText={initials(displayName)}
              statusLabel={lead.status}
            >
              <RecordQuickActions
                only={["note", "email", "call", "task"]}
                onAction={(a) => {
                  if (a === "call") void onCallLead();
                  else if (a === "note") setLeftTab("activity");
                  else if (a === "email" && email) window.location.href = `mailto:${email}`;
                  else if (a === "task") {
                    const d = new Date(duePresetIso("business3"));
                    const pad = (n: number) => String(n).padStart(2, "0");
                    setTaskDraft({
                      ...EMPTY_TASK_DRAFT,
                      due_at: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`,
                      associations: [
                        {
                          object_type: "lead",
                          object_id: lead.id,
                          label: lead.title,
                        },
                        ...(lead.contact_id
                          ? [
                              {
                                object_type: "contact" as const,
                                object_id: lead.contact_id,
                                label:
                                  lead.contact?.full_name ||
                                  lead.contact?.email ||
                                  lead.contact_id,
                              },
                            ]
                          : []),
                      ],
                    });
                    setTaskOpen(true);
                  }
                }}
                disabled={{
                  call: !phone || dialer.busy,
                  note: !lead.contact_id,
                  email: !email,
                }}
                busy={{ call: dialer.busy }}
              />
            </RecordHeaderCard>
            <KeyInfoCard
              storageKey="bizvoice.lead.keyinfo.hidden"
              fields={keyFields}
            />
          </>
        }
        activity={
          <div className="space-y-4">
            <RecordTabs
              tabs={[
                { id: "calls", label: "Calls", count: lead.calls.length },
                { id: "activity", label: "Activity", count: lead.timeline.length },
              ]}
              active={leftTab}
              onChange={(id) => setLeftTab(id as LeftTab)}
            />
            {leftTab === "activity" && lead.contact_id ? (
              <div className="flex gap-2">
                <input
                  className="h-9 flex-1 rounded-[6px] border border-line bg-white px-3 text-sm"
                  placeholder="Leave a note…"
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                />
                <button
                  type="button"
                  disabled={busy || !noteText.trim()}
                  onClick={() => void onAddNote()}
                  className="rounded-full bg-primary px-3 py-1.5 text-xs text-white disabled:opacity-40"
                >
                  Note
                </button>
              </div>
            ) : null}

            {leftTab === "calls" ? (
              <div className="card p-4">
                <RecordCallsPanel
                  layout="split"
                  calls={lead.calls}
                  selectedId={selectedCallId}
                  onSelect={setSelectedCallId}
                  onRefresh={() => void load()}
                  emptyLabel="Linked voice calls will show up here with duration and transcript."
                  renderMeta={(call) =>
                    formatCallTotal(call.cost) ? (
                      <span> · {formatCallTotal(call.cost)}</span>
                    ) : null
                  }
                  renderDetail={(call) =>
                    call.cost?.available ? (
                      <div className="rounded-[6px] border border-line bg-white px-3 py-2.5 text-xs">
                        <div className="mb-1.5 text-[10px] text-text-muted">
                          Cost · {aiCostLabel(call.cost.openai?.provider)} + Vobiz
                        </div>
                        <div className="grid grid-cols-3 gap-2">
                          <div>
                            <div className="text-text-muted">
                              {aiCostLabel(call.cost.openai?.provider)}
                            </div>
                            <div className="text-text">
                              {call.cost.openai?.amount != null
                                ? `${formatMoney(
                                    call.cost.openai.amount,
                                    call.cost.openai.currency || "USD",
                                  )}${call.cost.openai.estimated ? " est." : ""}`
                                : "—"}
                            </div>
                          </div>
                          <div>
                            <div className="text-text-muted">Vobiz</div>
                            <div className="text-text">
                              {call.cost.vobiz?.amount != null
                                ? `${formatMoney(
                                    call.cost.vobiz.amount,
                                    call.cost.vobiz.currency || "USD",
                                  )}${call.cost.vobiz.estimated ? " est." : ""}`
                                : "—"}
                            </div>
                          </div>
                          <div>
                            <div className="text-text-muted">Total</div>
                            <div className="text-text">{formatCallTotal(call.cost) ?? "—"}</div>
                          </div>
                        </div>
                      </div>
                    ) : null
                  }
                />
              </div>
            ) : lead.timeline.length === 0 ? (
              <div className="card px-4 py-10 text-center text-sm text-text-muted">
                Notes, status changes, and system events will appear on this timeline.
              </div>
            ) : (
              <ol className="space-y-2">
                {lead.timeline.map((item) => (
                  <li key={`${item.kind}-${item.id}`} className="card p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <StatusPill tone="muted">
                        {item.activity_type || item.kind}
                      </StatusPill>
                      <time className="text-xs text-text-muted">
                        {formatWhen(item.occurred_at)}
                      </time>
                    </div>
                    <div className="mt-1.5 text-sm text-text">
                      {item.subject || item.activity_type || item.kind}
                    </div>
                    {item.body ? (
                      <p className="mt-1 line-clamp-4 whitespace-pre-wrap text-xs text-text-muted">
                        {item.body}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ol>
            )}
          </div>
        }
        associations={
          <>
            <AssociationCard
              title="Contacts"
              items={
                lead.contact
                  ? [
                      {
                        id: lead.contact.id,
                        title:
                          lead.contact.full_name || lead.contact.email || "Contact",
                        subtitle: lead.contact.email || lead.contact.phone_e164,
                        href: `/app/contacts/${lead.contact.id}`,
                        badge: "Primary",
                      },
                    ]
                  : []
              }
              emptyLabel="No contact linked to this lead."
              onAdd={() => router.push("/app/contacts")}
            />
            <AssociationCard
              title="Companies"
              items={
                lead.company
                  ? [
                      {
                        id: lead.company.id,
                        title: lead.company.name,
                        badge: "Primary",
                        href: "/app/companies",
                      },
                    ]
                  : []
              }
              emptyLabel="No company associated."
            />
            <AssociationCard
              title="Deals"
              items={deals.map((d) => ({
                id: d.id,
                title: d.name,
                subtitle:
                  d.amount != null ? `${d.currency} ${d.amount}` : d.status,
                href: `/app/deals/${d.id}`,
              }))}
              emptyLabel="Track revenue opportunities from this lead."
              onAdd={() => setDealOpen(true)}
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

      <SlideOver
        open={dealOpen}
        title="Create deal"
        onClose={() => setDealOpen(false)}
        footer={
          <button
            type="button"
            disabled={busy || !dealName.trim()}
            onClick={() => void onCreateDeal()}
            className="rounded-full bg-primary px-4 py-2.5 text-sm text-white disabled:opacity-40"
          >
            Create deal
          </button>
        }
      >
        <label className="block text-sm">
          Deal name
          <input
            className="mt-1.5 h-11 w-full rounded-[6px] border border-line px-3 text-sm"
            value={dealName}
            onChange={(e) => setDealName(e.target.value)}
            placeholder="Opportunity name"
            autoFocus
          />
        </label>
      </SlideOver>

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
