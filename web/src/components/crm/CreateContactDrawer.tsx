"use client";

import { useEffect, useState } from "react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";
import type { CompanyItem } from "@/lib/api/crm";

export type ContactFormValues = {
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  phone_e164: string;
  company_id: string;
  lifecycle_status: string;
  lead_status: string;
  job_title: string;
  notes: string;
};

const DEFAULT: ContactFormValues = {
  email: "",
  first_name: "",
  last_name: "",
  full_name: "",
  phone_e164: "",
  company_id: "",
  lifecycle_status: "lead",
  lead_status: "",
  job_title: "",
  notes: "",
};

const LIFECYCLES = [
  "subscriber",
  "lead",
  "marketing_qualified_lead",
  "sales_qualified_lead",
  "opportunity",
  "customer",
  "evangelist",
  "other",
] as const;

const LEAD_STATUSES = [
  { value: "", label: "—" },
  { value: "new", label: "New" },
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In Progress" },
  { value: "open_deal", label: "Open Deal" },
  { value: "unqualified", label: "Unqualified" },
  { value: "attempted_to_contact", label: "Attempted to Contact" },
  { value: "connected", label: "Connected" },
  { value: "bad_timing", label: "Bad Timing" },
] as const;

type FieldDef = {
  key: keyof ContactFormValues;
  label: string;
  type?: "text" | "email" | "select" | "textarea";
};

type Props = {
  open: boolean;
  onClose: () => void;
  onSubmit: (
    values: ContactFormValues,
    opts?: { addAnother?: boolean },
  ) => Promise<void>;
  companies: CompanyItem[];
  busy?: boolean;
  fields?: FieldDef[];
  onEditForm?: () => void;
  title?: string;
  helperText?: string;
  defaultLifecycle?: string;
};

const DEFAULT_FIELDS: FieldDef[] = [
  { key: "email", label: "Email", type: "email" },
  { key: "first_name", label: "First name", type: "text" },
  { key: "last_name", label: "Last name", type: "text" },
  { key: "job_title", label: "Job title", type: "text" },
  { key: "phone_e164", label: "Phone number", type: "text" },
  { key: "lifecycle_status", label: "Lifecycle stage", type: "select" },
  { key: "lead_status", label: "Lead status", type: "select" },
  { key: "company_id", label: "Company", type: "select" },
];

const fieldClass =
  "h-9 w-full rounded-[6px] border border-line px-3 text-sm outline-none focus:border-line-strong";

export function CreateContactDrawer({
  open,
  onClose,
  onSubmit,
  companies,
  busy = false,
  fields = DEFAULT_FIELDS,
  onEditForm,
  title = "Create Contact",
  helperText = "Start by entering the Contact's name, email, or both.",
  defaultLifecycle,
}: Props) {
  const [values, setValues] = useState<ContactFormValues>(DEFAULT);

  useEffect(() => {
    if (open) {
      setValues({
        ...DEFAULT,
        lifecycle_status: defaultLifecycle || "lead",
      });
    }
  }, [open, defaultLifecycle]);

  const composedName =
    values.full_name.trim() ||
    [values.first_name, values.last_name].filter(Boolean).join(" ").trim();

  const canCreate = Boolean(
    values.email.trim() || composedName || values.phone_e164.trim(),
  );

  function setField<K extends keyof ContactFormValues>(
    key: K,
    value: ContactFormValues[K],
  ) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function submitAndMaybeReset(addAnother: boolean) {
    const payload: ContactFormValues = {
      ...values,
      full_name: composedName,
    };
    await onSubmit(payload, { addAnother });
    if (addAnother) {
      setValues({
        ...DEFAULT,
        lifecycle_status: defaultLifecycle || "lead",
      });
    }
  }

  return (
    <SlideOver
      open={open}
      title={title}
      onClose={onClose}
      footer={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            disabled={!canCreate || busy}
            onClick={() => void submitAndMaybeReset(false)}
          >
            Create
          </Button>
          <Button
            variant="secondary"
            disabled={!canCreate || busy}
            onClick={() => void submitAndMaybeReset(true)}
          >
            Create and add another
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </div>
      }
    >
      {onEditForm ? (
        <button
          type="button"
          onClick={onEditForm}
          className="mb-4 text-xs font-normal text-info hover:underline"
        >
          Edit this form
        </button>
      ) : null}
      <p className="mb-4 text-sm text-text-muted">{helperText}</p>
      <div className="space-y-4">
        {fields.map((field) => {
          const value = values[field.key] ?? "";
          if (field.key === "company_id") {
            return (
              <label key={field.key} className="block">
                <span className="mb-1.5 block text-sm font-medium text-text">
                  {field.label}
                </span>
                <select
                  className={fieldClass}
                  value={String(value)}
                  onChange={(e) => setField("company_id", e.target.value)}
                >
                  <option value="">No company</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
            );
          }
          if (field.key === "lifecycle_status") {
            return (
              <label key={field.key} className="block">
                <span className="mb-1.5 block text-sm font-medium text-text">
                  {field.label}
                </span>
                <select
                  className={fieldClass}
                  value={String(value)}
                  onChange={(e) => setField("lifecycle_status", e.target.value)}
                >
                  {LIFECYCLES.map((s) => (
                    <option key={s} value={s}>
                      {s.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </label>
            );
          }
          if (field.key === "lead_status") {
            return (
              <label key={field.key} className="block">
                <span className="mb-1.5 block text-sm font-medium text-text">
                  {field.label}
                </span>
                <select
                  className={fieldClass}
                  value={String(value)}
                  onChange={(e) => setField("lead_status", e.target.value)}
                >
                  {LEAD_STATUSES.map((s) => (
                    <option key={s.value || "empty"} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
            );
          }
          if (field.type === "textarea") {
            return (
              <label key={field.key} className="block">
                <span className="mb-1.5 block text-sm font-medium text-text">
                  {field.label}
                </span>
                <textarea
                  className="min-h-[88px] w-full rounded-[6px] border border-line px-3 py-2 text-sm outline-none focus:border-line-strong"
                  value={String(value)}
                  onChange={(e) =>
                    setField(
                      field.key,
                      e.target.value as ContactFormValues[typeof field.key],
                    )
                  }
                />
              </label>
            );
          }
          return (
            <label key={field.key} className="block">
              <span className="mb-1.5 block text-sm font-medium text-text">
                {field.label}
              </span>
              <input
                type={field.type === "email" ? "email" : "text"}
                className={fieldClass}
                value={String(value)}
                onChange={(e) =>
                  setField(
                    field.key,
                    e.target.value as ContactFormValues[typeof field.key],
                  )
                }
              />
            </label>
          );
        })}
      </div>
    </SlideOver>
  );
}
