"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Trash2 } from "lucide-react";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  deleteCompany,
  getCompany,
  listCompanyContacts,
  listCompanyDeals,
  updateCompany,
  type CompanyDetail,
} from "@/lib/api/crm";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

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

function CompanyDetailInner() {
  const params = useParams<{ id: string }>();
  const companyId = params?.id;
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const [company, setCompany] = useState<CompanyDetail | null>(null);
  const [contacts, setContacts] = useState<
    {
      id: string;
      full_name: string | null;
      email: string | null;
      is_primary: boolean;
    }[]
  >([]);
  const [deals, setDeals] = useState<
    { id: string; name: string; amount: number | null; currency: string }[]
  >([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!companyId) return;
    try {
      const [c, cos, ds] = await Promise.all([
        getCompany(companyId),
        listCompanyContacts(companyId).catch(() => ({ items: [] })),
        listCompanyDeals(companyId).catch(() => ({ items: [] })),
      ]);
      setCompany(c);
      setContacts(cos.items ?? []);
      setDeals(ds.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load company"));
    }
  }, [companyId]);

  useEffect(() => {
    if (!ready || !tenantId || !companyId) return;
    void load();
  }, [ready, tenantId, companyId, load]);

  async function saveField(patch: Parameters<typeof updateCompany>[1]) {
    if (!companyId) return;
    setBusy(true);
    try {
      const updated = await updateCompany(companyId, patch);
      setCompany(updated);
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  if (!company && !error) {
    return <p className="p-6 text-sm text-text-muted">Loading company…</p>;
  }

  return (
    <div className="space-y-4 pb-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/app/companies/views/all/list"
          className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
        >
          <ArrowLeft className="h-4 w-4" />
          Companies
        </Link>
        <Button
          variant="secondary"
          className="h-8 text-xs text-alert"
          disabled={busy}
          onClick={() => {
            if (!companyId || !confirm("Delete this company?")) return;
            void deleteCompany(companyId)
              .then(() => router.push("/app/companies/views/all/list"))
              .catch((err) => setError(errMessage(err, "Delete failed")));
          }}
        >
          <Trash2 className="h-3.5 w-3.5" />
          Delete
        </Button>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      {company ? (
        <>
          <Panel className="p-5">
            <h1 className="display text-[24px] font-medium tracking-tight text-text">
              {company.name}
            </h1>
            <p className="mt-1 text-sm text-text-muted">
              {company.domain || "No domain"} ·{" "}
              {company.owner?.full_name ||
                company.owner?.email ||
                "No owner"}
            </p>
          </Panel>

          <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
            <Panel className="p-5">
              <h2 className="mb-4 text-sm font-semibold text-text">
                Key information
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    ["domain", "Company domain name", company.domain],
                    ["industry", "Industry", company.industry],
                    ["company_type", "Type", company.company_type],
                    ["city", "City", company.city],
                    ["state", "State/Region", company.state],
                    ["postal_code", "Postal code", company.postal_code],
                    [
                      "number_of_employees",
                      "Number of employees",
                      company.number_of_employees,
                    ],
                    ["phone", "Phone", company.phone],
                    ["country", "Country/Region", company.country],
                  ] as const
                ).map(([key, label, value]) => (
                  <label key={key} className="block text-sm">
                    <span className="mb-1 block text-xs text-text-soft">
                      {label}
                    </span>
                    <input
                      className="h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                      defaultValue={value || ""}
                      disabled={busy}
                      onBlur={(e) => {
                        const next = e.target.value.trim() || null;
                        if ((value || null) === next) return;
                        void saveField({ [key]: next });
                      }}
                    />
                  </label>
                ))}
                <label className="block text-sm">
                  <span className="mb-1 block text-xs text-text-soft">
                    Lifecycle stage
                  </span>
                  <select
                    className="h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                    value={company.lifecycle_status || "lead"}
                    disabled={busy}
                    onChange={(e) =>
                      void saveField({ lifecycle_status: e.target.value })
                    }
                  >
                    {LIFECYCLES.map((s) => (
                      <option key={s} value={s}>
                        {s.replace(/_/g, " ")}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </Panel>

            <div className="space-y-4">
              <Panel className="p-4">
                <h2 className="mb-3 text-sm font-semibold text-text">
                  Contacts ({company.contact_count ?? contacts.length})
                </h2>
                <ul className="space-y-2">
                  {contacts.map((c) => (
                    <li key={c.id}>
                      <Link
                        href={`/app/contacts/${c.id}`}
                        className="text-sm text-info hover:underline"
                      >
                        {c.full_name || c.email || "Untitled"}
                        {c.is_primary ? (
                          <span className="ml-1 text-xs text-text-soft">
                            · primary
                          </span>
                        ) : null}
                      </Link>
                    </li>
                  ))}
                  {!contacts.length ? (
                    <li className="text-xs text-text-soft">No contacts linked.</li>
                  ) : null}
                </ul>
              </Panel>
              <Panel className="p-4">
                <h2 className="mb-3 text-sm font-semibold text-text">
                  Deals ({company.deal_count ?? deals.length})
                </h2>
                <ul className="space-y-2">
                  {deals.map((d) => (
                    <li key={d.id}>
                      <Link
                        href={`/app/deals/${d.id}`}
                        className="text-sm text-info hover:underline"
                      >
                        {d.name}
                      </Link>
                    </li>
                  ))}
                  {!deals.length ? (
                    <li className="text-xs text-text-soft">No deals linked.</li>
                  ) : null}
                </ul>
              </Panel>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}

export default function CompanyDetailPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading company…</p>
      }
    >
      <CompanyDetailInner />
    </Suspense>
  );
}
