"use client";

import { useEffect, useMemo, useState } from "react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  listCompanies,
  listContacts,
  listTenantMembers,
  type CompanyItem,
  type ContactItem,
  type TenantMember,
} from "@/lib/api/crm";
import {
  createDeal,
  type PipelineItem,
  type PipelineStage,
} from "@/lib/api/sales";

export type DealDraft = {
  name: string;
  pipeline_id: string;
  stage_id: string;
  amount: string;
  currency: string;
  expected_close_date: string;
  owner_user_id: string;
  deal_type: string;
  priority: string;
  description: string;
  contact_id: string;
  company_id: string;
};

export const EMPTY_DEAL_DRAFT: DealDraft = {
  name: "",
  pipeline_id: "",
  stage_id: "",
  amount: "",
  currency: "USD",
  expected_close_date: "",
  owner_user_id: "",
  deal_type: "",
  priority: "",
  description: "",
  contact_id: "",
  company_id: "",
};

const DEAL_TYPES = [
  { value: "", label: "—" },
  { value: "newbusiness", label: "New business" },
  { value: "existingbusiness", label: "Existing business" },
] as const;

const PRIORITIES = [
  { value: "", label: "—" },
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
] as const;

const fieldClass =
  "h-9 w-full rounded-[6px] border border-line px-3 text-sm outline-none focus:border-line-strong";

function todayIsoDate(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

type Props = {
  open: boolean;
  onClose: () => void;
  onCreated: () => void | Promise<void>;
  pipelines: PipelineItem[];
  tenantId: string | null;
  currentUserId?: string | null;
  initialPipelineId?: string;
  initialStageId?: string;
};

export function CreateDealDrawer({
  open,
  onClose,
  onCreated,
  pipelines,
  tenantId,
  currentUserId,
  initialPipelineId,
  initialStageId,
}: Props) {
  const [draft, setDraft] = useState<DealDraft>(EMPTY_DEAL_DRAFT);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [addAnother, setAddAnother] = useState(false);

  const stages: PipelineStage[] = useMemo(() => {
    const pipe =
      pipelines.find((p) => p.id === draft.pipeline_id) ?? pipelines[0];
    return [...(pipe?.stages ?? [])].sort((a, b) => a.position - b.position);
  }, [pipelines, draft.pipeline_id]);

  useEffect(() => {
    if (!open) return;
    const pipeId =
      initialPipelineId ||
      pipelines.find((p) => p.is_default)?.id ||
      pipelines[0]?.id ||
      "";
    const pipe = pipelines.find((p) => p.id === pipeId);
    const stageId =
      initialStageId ||
      [...(pipe?.stages ?? [])].sort((a, b) => a.position - b.position)[0]?.id ||
      "";
    setDraft({
      ...EMPTY_DEAL_DRAFT,
      name: "",
      pipeline_id: pipeId,
      stage_id: stageId,
      expected_close_date: todayIsoDate(),
      owner_user_id: currentUserId || "",
      currency: "USD",
    });
    setError(null);
    setAddAnother(false);
  }, [open, pipelines, initialPipelineId, initialStageId, currentUserId]);

  useEffect(() => {
    if (!open || !tenantId) return;
    let cancelled = false;
    void (async () => {
      try {
        const [m, c, co] = await Promise.all([
          listTenantMembers(tenantId),
          listContacts({ limit: 100 }),
          listCompanies(),
        ]);
        if (cancelled) return;
        setMembers(m.items ?? []);
        setContacts(c.items ?? []);
        setCompanies(co.items ?? []);
      } catch {
        if (!cancelled) {
          setMembers([]);
          setContacts([]);
          setCompanies([]);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open, tenantId]);

  function setField<K extends keyof DealDraft>(key: K, value: DealDraft[K]) {
    setDraft((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "pipeline_id") {
        const pipe = pipelines.find((p) => p.id === value);
        const first = [...(pipe?.stages ?? [])].sort(
          (a, b) => a.position - b.position,
        )[0];
        next.stage_id = first?.id || "";
      }
      return next;
    });
  }

  const canCreate = Boolean(draft.name.trim() && draft.pipeline_id && draft.stage_id);

  async function submit(keepOpen: boolean) {
    if (!canCreate) return;
    setBusy(true);
    setError(null);
    try {
      await createDeal({
        name: draft.name.trim(),
        pipeline_id: draft.pipeline_id,
        stage_id: draft.stage_id,
        amount: draft.amount.trim() ? draft.amount.trim() : null,
        currency: draft.currency || "USD",
        expected_close_date: draft.expected_close_date || null,
        owner_user_id: draft.owner_user_id || null,
        deal_type: draft.deal_type || null,
        priority: draft.priority || null,
        description: draft.description.trim() || null,
        contact_id: draft.contact_id || null,
        company_id: draft.company_id || null,
      });
      await onCreated();
      if (keepOpen) {
        setDraft((prev) => ({
          ...prev,
          name: "",
          amount: "",
          description: "",
          contact_id: "",
          company_id: "",
          expected_close_date: todayIsoDate(),
        }));
        setAddAnother(true);
      } else {
        onClose();
      }
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message || "Create failed"
          : err instanceof Error
            ? err.message
            : "Create failed";
      setError(msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SlideOver
      open={open}
      title="Create deal"
      onClose={onClose}
      footer={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            disabled={!canCreate || busy}
            onClick={() => void submit(false)}
          >
            Create
          </Button>
          <Button
            variant="secondary"
            disabled={!canCreate || busy}
            onClick={() => void submit(true)}
          >
            Create and add another
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </div>
      }
    >
      <p className="mb-4 text-sm text-text-muted">
        {addAnother
          ? "Deal created. Add another below."
          : "Deal name, pipeline, and stage are required."}
      </p>
      {error ? (
        <p className="mb-3 rounded-[6px] border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="space-y-4">
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Deal name <span className="text-rose-600">*</span>
          </span>
          <input
            className={fieldClass}
            value={draft.name}
            onChange={(e) => setField("name", e.target.value)}
            autoFocus
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Pipeline <span className="text-rose-600">*</span>
          </span>
          <select
            className={fieldClass}
            value={draft.pipeline_id}
            onChange={(e) => setField("pipeline_id", e.target.value)}
          >
            {pipelines.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
                {p.is_default ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Deal stage <span className="text-rose-600">*</span>
          </span>
          <select
            className={fieldClass}
            value={draft.stage_id}
            onChange={(e) => setField("stage_id", e.target.value)}
          >
            {stages.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
                {s.probability != null ? ` (${s.probability}%)` : ""}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-text">
              Amount
            </span>
            <input
              className={fieldClass}
              inputMode="decimal"
              value={draft.amount}
              onChange={(e) => setField("amount", e.target.value)}
              placeholder="0.00"
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-text">
              Close date
            </span>
            <input
              type="date"
              className={fieldClass}
              value={draft.expected_close_date}
              onChange={(e) => setField("expected_close_date", e.target.value)}
            />
          </label>
        </div>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Deal owner
          </span>
          <select
            className={fieldClass}
            value={draft.owner_user_id}
            onChange={(e) => setField("owner_user_id", e.target.value)}
          >
            <option value="">Unassigned</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.full_name || m.email}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-text">
              Deal type
            </span>
            <select
              className={fieldClass}
              value={draft.deal_type}
              onChange={(e) => setField("deal_type", e.target.value)}
            >
              {DEAL_TYPES.map((t) => (
                <option key={t.value || "none"} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-text">
              Priority
            </span>
            <select
              className={fieldClass}
              value={draft.priority}
              onChange={(e) => setField("priority", e.target.value)}
            >
              {PRIORITIES.map((p) => (
                <option key={p.value || "none"} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Associated contact
          </span>
          <select
            className={fieldClass}
            value={draft.contact_id}
            onChange={(e) => setField("contact_id", e.target.value)}
          >
            <option value="">None</option>
            {contacts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name || c.email || c.phone_e164 || c.id}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Associated company
          </span>
          <select
            className={fieldClass}
            value={draft.company_id}
            onChange={(e) => setField("company_id", e.target.value)}
          >
            <option value="">None</option>
            {companies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Description
          </span>
          <textarea
            className="min-h-[80px] w-full rounded-[6px] border border-line px-3 py-2 text-sm outline-none focus:border-line-strong"
            value={draft.description}
            onChange={(e) => setField("description", e.target.value)}
          />
        </label>
      </div>
    </SlideOver>
  );
}
