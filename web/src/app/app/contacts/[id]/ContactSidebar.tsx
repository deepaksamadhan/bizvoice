"use client";

import { useCallback, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AssociationCard,
  AssociationPicker,
  AttachmentsCard,
  type PickerOption,
} from "@/components/crm";
import { createCompany, listCompanies } from "@/lib/api/crm";
import { createDeal, listDeals, updateDeal } from "@/lib/api/sales";
import { createSupportTicket, listSupportTickets, updateSupportTicket } from "@/lib/api/support";
import { formatDate, labelize } from "@/lib/crm/format";
import type { ContactRecord } from "@/lib/crm/useContactRecord";

type PickerKind = "company" | "deal" | "ticket" | null;

function matches(q: string, ...values: (string | null | undefined)[]) {
  if (!q) return true;
  const needle = q.toLowerCase();
  return values.some((v) => v?.toLowerCase().includes(needle));
}

/** Right column: Companies, Deals, Tickets, Leads and Attachments. */
export function ContactSidebar({ record }: { record: ContactRecord }) {
  const router = useRouter();
  const { contact, deals, tickets, leads, pipelines, attachments, actions, reload } = record;
  const [picker, setPicker] = useState<PickerKind>(null);
  const contactId = contact?.id ?? "";

  const stageName = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of pipelines) for (const s of p.stages) map.set(s.id, s.name);
    return (id: string) => map.get(id) ?? "—";
  }, [pipelines]);

  const searchCompanies = useCallback(
    async (q: string): Promise<PickerOption[]> =>
      (await listCompanies(q || undefined)).items.map((c) => ({
        id: c.id,
        title: c.name,
        subtitle: c.domain,
      })),
    [],
  );

  const searchDeals = useCallback(
    async (q: string): Promise<PickerOption[]> =>
      (await listDeals()).items
        .filter((d) => matches(q, d.name))
        .slice(0, 50)
        .map((d) => ({ id: d.id, title: d.name, subtitle: labelize(d.status) })),
    [],
  );

  const searchTickets = useCallback(
    async (q: string): Promise<PickerOption[]> =>
      (await listSupportTickets()).items
        .filter((t) => matches(q, t.subject, String(t.number)))
        .slice(0, 50)
        .map((t) => ({ id: t.id, title: t.subject, subtitle: `#${t.number} · ${t.status}` })),
    [],
  );

  if (!contact) return null;
  const companies = contact.companies ?? [];

  return (
    <>
      <AssociationCard
        title="Companies"
        items={companies.map((c) => ({
          id: c.company_id,
          title: c.name,
          href: `/app/companies`,
          badge: c.is_primary ? "Primary" : null,
          label: c.label,
          lines: [
            ...(c.domain ? [{ label: "Domain", value: c.domain }] : []),
            ...(c.phone ? [{ label: "Phone", value: c.phone }] : []),
          ],
          menu: [
            ...(c.is_primary
              ? []
              : [
                  {
                    id: "primary",
                    label: "Set as primary",
                    onSelect: () => void actions.setPrimaryCompany(c.company_id),
                  },
                ]),
            {
              id: "remove",
              label: "Remove association",
              danger: true,
              onSelect: () => void actions.unlinkCompany(c.company_id),
            },
          ],
        }))}
        emptyLabel="See the businesses or organizations associated with this record."
        onAdd={() => setPicker("company")}
        viewAllHref="/app/companies"
        viewAllLabel="View all associated Companies"
      />

      <AssociationCard
        title="Deals"
        items={deals.map((d) => ({
          id: d.id,
          title: d.name,
          href: `/app/deals/${d.id}`,
          lines: [
            {
              label: "Amount",
              value: d.amount != null ? `${d.currency} ${d.amount.toLocaleString()}` : "—",
            },
            { label: "Close date", value: formatDate(d.expected_close_date) },
            { label: "Stage", value: stageName(d.stage_id) },
          ],
          menu: [
            {
              id: "remove",
              label: "Remove association",
              danger: true,
              onSelect: () =>
                void updateDeal(d.id, { clear_contact_id: true }).then(() => reload.deals()),
            },
          ],
        }))}
        emptyLabel="Track the revenue opportunities associated with this record."
        onAdd={() => setPicker("deal")}
        viewAllHref="/app/deals"
      />

      <AssociationCard
        title="Tickets"
        items={tickets.map((t) => ({
          id: t.id,
          title: t.subject,
          href: `/app/tickets/${t.id}`,
          lines: [
            { label: "Ticket", value: `#${t.number}` },
            { label: "Status", value: labelize(t.status) },
            { label: "Priority", value: labelize(t.priority) },
          ],
          menu: [
            {
              id: "remove",
              label: "Remove association",
              danger: true,
              onSelect: () =>
                void updateSupportTicket(t.id, { clear_contact_id: true }).then(() =>
                  reload.tickets(),
                ),
            },
          ],
        }))}
        emptyLabel="Track the customer requests associated with this record."
        onAdd={() => setPicker("ticket")}
        viewAllHref="/app/tickets"
      />

      <AssociationCard
        title="Leads"
        items={leads.map((l) => ({
          id: l.id,
          title: l.title,
          href: `/app/leads/${l.id}`,
          lines: [{ label: "Status", value: labelize(l.status) }],
        }))}
        emptyLabel="No leads linked to this contact."
        onAdd={() => router.push("/app/leads?create=1")}
        defaultOpen={leads.length > 0}
      />

      <AttachmentsCard
        items={attachments}
        onUpload={actions.uploadAttachment}
        onDownload={actions.downloadAttachment}
        onDelete={actions.deleteAttachment}
      />

      <AssociationPicker
        open={picker === "company"}
        onClose={() => setPicker(null)}
        objectLabel="company"
        onSearch={searchCompanies}
        linkedIds={companies.map((c) => c.company_id)}
        onLink={actions.linkCompany}
        withPrimary
        createFields={[
          { key: "name", label: "Company name", required: true },
          { key: "domain", label: "Company domain", placeholder: "example.com" },
          { key: "phone", label: "Phone number" },
        ]}
        onCreate={async (v, opts) => {
          const created = await createCompany({
            name: v.name.trim(),
            domain: v.domain?.trim() || undefined,
            phone: v.phone?.trim() || undefined,
          });
          await actions.linkCompany(created.id, opts);
        }}
      />

      <AssociationPicker
        open={picker === "deal"}
        onClose={() => setPicker(null)}
        objectLabel="deal"
        onSearch={searchDeals}
        linkedIds={deals.map((d) => d.id)}
        onLink={async (dealId) => {
          await updateDeal(dealId, { contact_id: contactId });
          await reload.deals();
        }}
        createFields={[
          { key: "name", label: "Deal name", required: true },
          { key: "amount", label: "Amount", type: "number" },
        ]}
        onCreate={async (v) => {
          await createDeal({
            name: v.name.trim(),
            amount: v.amount ? Number(v.amount) : null,
            contact_id: contactId,
            company_id: contact.company_id,
          });
          await reload.deals();
        }}
      />

      <AssociationPicker
        open={picker === "ticket"}
        onClose={() => setPicker(null)}
        objectLabel="ticket"
        onSearch={searchTickets}
        linkedIds={tickets.map((t) => t.id)}
        onLink={async (ticketId) => {
          await updateSupportTicket(ticketId, { contact_id: contactId });
          await reload.tickets();
        }}
        createFields={[
          { key: "subject", label: "Ticket name", required: true },
          { key: "description", label: "Description" },
        ]}
        onCreate={async (v) => {
          await createSupportTicket({
            subject: v.subject.trim(),
            description: v.description?.trim() || null,
            contact_id: contactId,
          });
          await reload.tickets();
        }}
      />
    </>
  );
}
