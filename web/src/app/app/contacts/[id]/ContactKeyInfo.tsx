"use client";

import { useState } from "react";
import { KeyInfoCard, PropertyField, SlideOver, type KeyField } from "@/components/crm";
import { formatWhen, labelize } from "@/lib/crm/format";
import type { ContactRecord } from "@/lib/crm/useContactRecord";

const LIFECYCLES = [
  "subscriber",
  "lead",
  "marketing_qualified_lead",
  "sales_qualified_lead",
  "opportunity",
  "customer",
  "evangelist",
  "other",
];

const LEAD_STATUSES = [
  "new",
  "open",
  "in_progress",
  "open_deal",
  "unqualified",
  "attempted_to_contact",
  "connected",
  "bad_timing",
];

const STANDARD_KEYS = new Set([
  "full_name",
  "phone_e164",
  "email",
  "company",
  "lifecycle_status",
  "lead_status",
  "job_title",
  "city",
  "notes",
  "source",
]);

const options = (values: string[]) => values.map((v) => ({ value: v, label: labelize(v) }));

/** Contact "Key information" card: owner, phone, city, lifecycle, lead status, last contacted. */
export function ContactKeyInfo({ record }: { record: ContactRecord }) {
  const { contact, members, formFields, actions } = record;
  const [allOpen, setAllOpen] = useState(false);
  if (!contact) return null;
  const meta = (contact.metadata ?? {}) as Record<string, unknown>;

  const memberOptions = members.map((m) => ({
    value: m.user_id,
    label: m.full_name || m.email,
  }));
  if (contact.owner && !memberOptions.some((o) => o.value === contact.owner?.user_id)) {
    memberOptions.push({
      value: contact.owner.user_id,
      label: contact.owner.full_name || contact.owner.email,
    });
  }

  const fields: KeyField[] = [
    {
      key: "owner",
      label: "Contact owner",
      type: "select",
      value: contact.owner_user_id ?? null,
      options: memberOptions,
      placeholder: "No owner",
      onSave: (v) =>
        actions.saveContact(v ? { owner_user_id: v } : { clear_owner: true }),
    },
    {
      key: "phone",
      label: "Phone number",
      type: "tel",
      value: contact.phone_e164,
      onSave: (v) => actions.saveContact({ phone_e164: v }),
    },
    {
      key: "email",
      label: "Email",
      type: "email",
      value: contact.email,
      onSave: (v) => actions.saveContact({ email: v }),
      defaultHidden: true,
    },
    {
      key: "job_title",
      label: "Job title",
      value: contact.job_title ?? null,
      onSave: (v) => actions.saveContact({ job_title: v }),
    },
    {
      key: "city",
      label: "City",
      value: contact.city ?? null,
      onSave: (v) => actions.saveContact({ city: v }),
    },
    {
      key: "lifecycle",
      label: "Lifecycle stage",
      type: "select",
      value: contact.lifecycle_status,
      options: options(LIFECYCLES),
      clearable: false,
      onSave: (v) => (v ? actions.saveContact({ lifecycle_status: v }) : undefined),
    },
    {
      key: "lead_status",
      label: "Lead status",
      type: "select",
      value: contact.lead_status ?? null,
      options: options(LEAD_STATUSES),
      onSave: (v) => actions.saveContact({ lead_status: v }),
    },
    {
      key: "last_contacted",
      label: "Last contacted",
      type: "readonly",
      value: contact.last_contacted_at ? formatWhen(contact.last_contacted_at) : null,
    },
    {
      key: "source",
      label: "Source",
      value: contact.source,
      onSave: (v) => actions.saveContact({ source: v }),
      defaultHidden: true,
    },
    {
      key: "notes",
      label: "Notes",
      type: "textarea",
      value: contact.notes,
      onSave: (v) => actions.saveContact({ notes: v }),
      defaultHidden: true,
    },
    ...formFields
      .filter((f) => !STANDARD_KEYS.has(f.key))
      .map<KeyField>((f) => ({
        key: `custom:${f.key}`,
        label: f.label,
        type: f.type === "textarea" ? "textarea" : f.type === "email" ? "email" : "text",
        value: meta[f.key] != null ? String(meta[f.key]) : null,
        defaultHidden: true,
        onSave: (v) => actions.saveContact({ metadata: { ...meta, [f.key]: v } }),
      })),
  ];

  const allFields: KeyField[] = [
    {
      key: "full_name",
      label: "Name",
      value: contact.full_name,
      onSave: (v) => actions.saveContact({ full_name: v }),
    },
    ...fields,
  ];

  return (
    <>
      <KeyInfoCard
        storageKey="bizvoice.contact.keyinfo.hidden"
        fields={fields}
        menu={[{ id: "all", label: "View all properties", onSelect: () => setAllOpen(true) }]}
      />
      <SlideOver open={allOpen} title="All properties" onClose={() => setAllOpen(false)}>
        <div className="divide-y divide-line/60">
          {allFields.map((field) => {
            const { key, ...props } = field;
            delete props.defaultHidden;
            return <PropertyField key={key} {...props} />;
          })}
        </div>
      </SlideOver>
    </>
  );
}
