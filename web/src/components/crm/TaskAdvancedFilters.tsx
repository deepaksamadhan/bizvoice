"use client";

import { useEffect, useMemo, useState } from "react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";
import { listCompanies, listContacts, type CompanyItem, type ContactItem } from "@/lib/api/crm";
import { listDeals, listLeads, type DealItem, type LeadItem } from "@/lib/api/sales";
import type { TaskFilterState } from "@/components/crm/TaskFilterBar";

type Props = {
  open: boolean;
  onClose: () => void;
  filters: TaskFilterState;
  onApply: (next: TaskFilterState) => void;
};

export function TaskAdvancedFilters({ open, onClose, filters, onApply }: Props) {
  const [objectType, setObjectType] = useState(
    filters.associatedType || "contact",
  );
  const [q, setQ] = useState("");
  const [pickId, setPickId] = useState(filters.associatedId || "");
  const [pickLabel, setPickLabel] = useState(filters.associatedLabel || "");
  const [priority, setPriority] = useState(filters.priority || "all");
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [leads, setLeads] = useState<LeadItem[]>([]);

  useEffect(() => {
    if (!open) return;
    setObjectType(filters.associatedType || "contact");
    setPickId(filters.associatedId || "");
    setPickLabel(filters.associatedLabel || "");
    setPriority(filters.priority || "all");
    void (async () => {
      const [c, co, d, l] = await Promise.all([
        listContacts({ limit: 200 }).catch(() => ({ items: [] as ContactItem[] })),
        listCompanies().catch(() => ({ items: [] as CompanyItem[] })),
        listDeals().catch(() => ({ items: [] as DealItem[] })),
        listLeads().catch(() => ({ items: [] as LeadItem[] })),
      ]);
      setContacts(c.items ?? []);
      setCompanies(co.items ?? []);
      setDeals(d.items ?? []);
      setLeads(l.items ?? []);
    })();
  }, [open, filters]);

  const choices = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (objectType === "company") {
      return companies
        .filter((c) => !needle || c.name.toLowerCase().includes(needle))
        .slice(0, 40)
        .map((c) => ({ id: c.id, label: c.name }));
    }
    if (objectType === "deal") {
      return deals
        .filter((d) => !needle || d.name.toLowerCase().includes(needle))
        .slice(0, 40)
        .map((d) => ({ id: d.id, label: d.name }));
    }
    if (objectType === "lead") {
      return leads
        .filter((l) => !needle || l.title.toLowerCase().includes(needle))
        .slice(0, 40)
        .map((l) => ({ id: l.id, label: l.title }));
    }
    return contacts
      .filter((c) => {
        const hay = `${c.full_name || ""} ${c.email || ""}`.toLowerCase();
        return !needle || hay.includes(needle);
      })
      .slice(0, 40)
      .map((c) => ({
        id: c.id,
        label: c.full_name || c.email || c.id,
      }));
  }, [objectType, q, contacts, companies, deals, leads]);

  return (
    <SlideOver
      open={open}
      title="All filters"
      onClose={onClose}
      widthClass="max-w-md"
      footer={
        <div className="flex gap-2">
          <Button
            onClick={() => {
              onApply({
                ...filters,
                priority,
                associatedType: pickId ? objectType : "",
                associatedId: pickId,
                associatedLabel: pickLabel,
              });
              onClose();
            }}
          >
            Apply
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              onApply({
                ...filters,
                priority: "all",
                associatedType: "",
                associatedId: "",
                associatedLabel: "",
              });
              onClose();
            }}
          >
            Clear advanced
          </Button>
        </div>
      }
    >
      <div className="space-y-5">
        <section>
          <h3 className="text-sm font-medium text-text">Association</h3>
          <p className="mt-1 text-sm text-text-muted">
            Filter by associated object
          </p>
          <div className="mt-2 inline-flex overflow-hidden rounded-[6px] border border-line">
            {(["contact", "company", "deal", "lead"] as const).map((t) => (
              <button
                key={t}
                type="button"
                className={`h-8 px-2.5 text-xs capitalize ${
                  objectType === t
                    ? "bg-bg-muted font-medium text-text"
                    : "text-text-muted"
                }`}
                onClick={() => {
                  setObjectType(t);
                  setPickId("");
                  setPickLabel("");
                  setQ("");
                }}
              >
                {t}
              </button>
            ))}
          </div>
          <input
            className="mt-2 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
            placeholder={`Search ${objectType}s…`}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <ul className="mt-2 max-h-48 overflow-y-auto rounded-[6px] border border-line">
            {choices.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className={`flex w-full px-3 py-2 text-left text-sm hover:bg-bg-muted ${
                    pickId === c.id ? "bg-primary-soft text-primary" : ""
                  }`}
                  onClick={() => {
                    setPickId(c.id);
                    setPickLabel(c.label);
                  }}
                >
                  {c.label}
                </button>
              </li>
            ))}
            {!choices.length ? (
              <li className="px-3 py-2 text-xs text-text-soft">No matches</li>
            ) : null}
          </ul>
        </section>

        <section>
          <h3 className="text-sm font-medium text-text">Priority</h3>
          <select
            className="mt-1.5 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
          >
            <option value="all">Any priority</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
        </section>
      </div>
    </SlideOver>
  );
}
