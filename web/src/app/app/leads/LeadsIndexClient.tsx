"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Columns3,
  Download,
  MoreHorizontal,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import {
  CreateContactDrawer,
  CrmBoard,
  CrmToolbar,
  CrmViewTabs,
  type ContactFormValues,
  type CrmBoardColumn,
} from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createContact,
  listCompanies,
  listContacts,
  type CompanyItem,
  type ContactItem,
} from "@/lib/api/crm";
import { listMembers } from "@/lib/api/rbac";
import {
  createLead,
  deleteLead,
  listLeads,
  updateLead,
  type LeadItem,
} from "@/lib/api/sales";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  LEAD_TABLE_COLUMNS,
  LEAD_VIEW_LABELS,
  LEAD_VIEWS,
  layoutToLeadViewType,
  leadDetailPath,
  leadViewTypeToLayout,
  leadsViewPath,
  type LeadColumnId,
  type LeadLayoutId,
  type LeadsSurface,
  type LeadViewId,
} from "@/lib/crm/leadsPaths";

const COLUMNS_STORAGE_KEY = "bizvoice.leads.columns.v1";

const STATUS_OPTIONS = [
  "new",
  "qualified",
  "disqualified",
  "converted",
] as const;

const BOARD_COLUMNS = [
  { id: "new", label: "New", tone: "blue" as const },
  { id: "qualified", label: "Qualified", tone: "green" as const },
  { id: "converted", label: "Converted", tone: "violet" as const },
  { id: "disqualified", label: "Disqualified", tone: "slate" as const },
] as const;

type StatusFilter = "all" | (typeof STATUS_OPTIONS)[number];

type Props = {
  view: LeadViewId;
  layout: LeadLayoutId;
  surface?: LeadsSurface;
};

type CreateDateFilter = "any" | "7d" | "30d" | "90d";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return "—";
  }
}

function sourceLabel(source: string | null): string {
  if (!source) return "—";
  return source.replace(/_/g, " ");
}

function statusTone(
  status: string,
): "success" | "info" | "warn" | "violet" | "muted" {
  const s = status.toLowerCase();
  if (s === "qualified" || s === "converted") return "success";
  if (s === "disqualified") return "muted";
  if (s === "new") return "info";
  return "violet";
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function csvEscape(value: string): string {
  if (/[",\n]/.test(value)) return `"${value.replace(/"/g, '""')}"`;
  return value;
}

function defaultColumnState(): Record<LeadColumnId, boolean> {
  return Object.fromEntries(
    LEAD_TABLE_COLUMNS.map((c) => [c.id, c.defaultOn]),
  ) as Record<LeadColumnId, boolean>;
}

function loadColumnState(): Record<LeadColumnId, boolean> {
  if (typeof window === "undefined") return defaultColumnState();
  try {
    const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return defaultColumnState();
    const parsed = JSON.parse(raw) as Partial<Record<LeadColumnId, boolean>>;
    return { ...defaultColumnState(), ...parsed, title: true };
  } catch {
    return defaultColumnState();
  }
}

export function LeadsIndexClient({
  view,
  layout,
  surface = "crm",
}: Props) {
  const { ready, tenantId, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const viewType = layoutToLeadViewType(layout);
  const indexPath = leadsViewPath(view, layout, { surface });

  const [items, setItems] = useState<LeadItem[]>([]);
  const [total, setTotal] = useState(0);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [memberLabels, setMemberLabels] = useState<
    { user_id: string; label: string }[]
  >([]);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [createDateFilter, setCreateDateFilter] =
    useState<CreateDateFilter>("any");
  const [missingOwnerOnly, setMissingOwnerOnly] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [dataQualityOpen, setDataQualityOpen] = useState(false);
  const [duplicatesOpen, setDuplicatesOpen] = useState(false);
  const [rowMenuId, setRowMenuId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyBulk, setBusyBulk] = useState(false);
  const [bulkStatus, setBulkStatus] = useState<string>("qualified");
  const [columns, setColumns] =
    useState<Record<LeadColumnId, boolean>>(defaultColumnState);

  useEffect(() => {
    setColumns(loadColumnState());
  }, []);

  useEffect(() => {
    if (searchParams.get("create") === "1") setCreateOpen(true);
  }, [searchParams]);

  const contactById = useMemo(() => {
    const map = new Map<string, ContactItem>();
    for (const c of contacts) map.set(c.id, c);
    return map;
  }, [contacts]);

  const companyById = useMemo(() => {
    const map = new Map<string, CompanyItem>();
    for (const c of companies) map.set(c.id, c);
    return map;
  }, [companies]);

  const load = useCallback(async () => {
    try {
      const ownerFilter =
        view === "my" && user?.id
          ? { owner_user_id: user.id }
          : missingOwnerOnly
            ? { unassigned: true as const }
            : {};
      const statusParam =
        view === "new"
          ? "new"
          : statusFilter !== "all"
            ? statusFilter
            : undefined;
      const [leadsRes, cos, cts, members] = await Promise.all([
        listLeads({
          q: appliedSearch || undefined,
          status: statusParam,
          limit: 500,
          ...ownerFilter,
        }),
        listCompanies({ limit: 500 }),
        listContacts({ limit: 500 }),
        tenantId
          ? listMembers(tenantId).catch(() => ({ items: [] }))
          : Promise.resolve({ items: [] }),
      ]);
      setItems(leadsRes.items ?? []);
      setTotal((leadsRes.items ?? []).length);
      setCompanies(cos.items ?? []);
      setContacts(cts.items ?? []);
      setMemberLabels(
        (members.items ?? []).map((m) => ({
          user_id: m.user_id,
          label: m.full_name || m.email,
        })),
      );
      setSelected(new Set());
      setError(null);
    } catch (err) {
      setItems([]);
      setTotal(0);
      setError(errMessage(err, "Failed to load leads"));
    }
  }, [
    appliedSearch,
    statusFilter,
    view,
    user?.id,
    tenantId,
    missingOwnerOnly,
  ]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const visibleItems = useMemo(() => {
    let next = items;
    if (view === "new" && statusFilter !== "all") {
      next = next.filter((l) => l.status === statusFilter);
    }
    if (createDateFilter !== "any") {
      const days =
        createDateFilter === "7d" ? 7 : createDateFilter === "30d" ? 30 : 90;
      const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
      next = next.filter((l) => {
        if (!l.created_at) return false;
        const t = new Date(l.created_at).getTime();
        return !Number.isNaN(t) && t >= cutoff;
      });
    }
    return next;
  }, [items, createDateFilter, statusFilter, view]);

  const tabs = useMemo(
    () =>
      LEAD_VIEWS.map((id) => ({
        id,
        label: LEAD_VIEW_LABELS[id],
      })),
    [],
  );

  const boardColumns: CrmBoardColumn<LeadItem>[] = useMemo(() => {
    return BOARD_COLUMNS.map((col) => ({
      id: col.id,
      label: col.label,
      tone: col.tone,
      items: visibleItems.filter((l) => l.status === col.id),
    }));
  }, [visibleItems]);

  const dataQuality = useMemo(() => {
    const missingOwner = items.filter((l) => !l.owner_user_id).length;
    const missingCompany = items.filter((l) => !l.company_id).length;
    const missingContact = items.filter((l) => !l.contact_id).length;
    return { missingOwner, missingCompany, missingContact };
  }, [items]);

  const visibleColumns = useMemo(
    () => LEAD_TABLE_COLUMNS.filter((c) => columns[c.id]),
    [columns],
  );

  function persistColumns(next: Record<LeadColumnId, boolean>) {
    const withTitle = { ...next, title: true };
    setColumns(withTitle);
    try {
      window.localStorage.setItem(
        COLUMNS_STORAGE_KEY,
        JSON.stringify(withTitle),
      );
    } catch {
      /* ignore */
    }
  }

  function navigate(nextView: LeadViewId, nextLayout: LeadLayoutId) {
    const qs = searchParams.get("create") === "1" ? "?create=1" : "";
    router.replace(`${leadsViewPath(nextView, nextLayout, { surface })}${qs}`);
  }

  function changeViewType(type: "table" | "board") {
    navigate(view, leadViewTypeToLayout(type));
  }

  function openCreate() {
    setCreateOpen(true);
    setActionsOpen(false);
    router.replace(leadsViewPath(view, layout, { create: true, surface }));
  }

  function closeCreate() {
    setCreateOpen(false);
    router.replace(indexPath);
  }

  function ownerLabel(lead: LeadItem): string {
    if (!lead.owner_user_id) return "No owner";
    if (user?.id && lead.owner_user_id === user.id) return "You";
    const match = memberLabels.find((m) => m.user_id === lead.owner_user_id);
    return match?.label || "Assigned";
  }

  function contactLine(lead: LeadItem): string {
    const contact = lead.contact_id
      ? contactById.get(lead.contact_id)
      : undefined;
    if (!contact) return "—";
    return contact.email || contact.phone_e164 || "—";
  }

  function companyName(lead: LeadItem): string {
    if (!lead.company_id) return "—";
    return companyById.get(lead.company_id)?.name || "—";
  }

  function cellValue(lead: LeadItem, col: LeadColumnId): string {
    switch (col) {
      case "title":
        return lead.title;
      case "status":
        return lead.status;
      case "source":
        return sourceLabel(lead.source);
      case "owner":
        return ownerLabel(lead);
      case "company":
        return companyName(lead);
      case "last_activity":
        return formatWhen(lead.updated_at);
      case "created":
        return formatWhen(lead.created_at);
      case "contact":
        return contactLine(lead);
      default:
        return "—";
    }
  }

  async function moveStatus(id: string, status: string) {
    try {
      await updateLead(id, { status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function onCreate(values: ContactFormValues) {
    const title =
      values.full_name.trim() ||
      values.email.trim() ||
      values.phone_e164.trim();
    if (!title) return;
    setBusy(true);
    try {
      const contact = await createContact({
        full_name: values.full_name.trim() || null,
        phone_e164: values.phone_e164.trim() || null,
        email: values.email.trim() || null,
        company_id: values.company_id || null,
        lifecycle_status: values.lifecycle_status || "lead",
        notes: values.notes?.trim() || null,
      });
      await createLead({
        title,
        contact_id: contact.id,
        company_id: values.company_id || contact.company_id || null,
        source: "manual",
        status: "new",
      });
      closeCreate();
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function qualifyLead(lead: LeadItem) {
    setRowMenuId(null);
    try {
      await updateLead(lead.id, { status: "qualified" });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function onDeleteLead(id: string, name: string) {
    if (!window.confirm(`Delete lead “${name}”? This cannot be undone.`)) {
      return;
    }
    try {
      await deleteLead(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    }
  }

  async function runBulkStatus() {
    if (!selected.size) return;
    setBusyBulk(true);
    try {
      for (const id of selected) {
        await updateLead(id, { status: bulkStatus });
      }
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk update failed"));
    } finally {
      setBusyBulk(false);
    }
  }

  async function runBulkDelete() {
    if (!selected.size) return;
    if (
      !window.confirm(
        `Delete ${selected.size} lead${selected.size === 1 ? "" : "s"}? This cannot be undone.`,
      )
    ) {
      return;
    }
    setBusyBulk(true);
    try {
      for (const id of selected) {
        await deleteLead(id);
      }
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk delete failed"));
    } finally {
      setBusyBulk(false);
    }
  }

  function onExport() {
    const header = visibleColumns.map((c) => c.label);
    const lines = [header.map(csvEscape).join(",")];
    for (const lead of visibleItems) {
      lines.push(
        visibleColumns
          .map((col) => csvEscape(cellValue(lead, col.id)))
          .join(","),
      );
    }
    const blob = new Blob([lines.join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    downloadBlob(blob, "leads-export.csv");
  }

  function onAddView() {
    window.alert(
      "Custom lead views are coming soon. Use All, My, or New leads for now.",
    );
  }

  const filterCount =
    (view === "my" ? 1 : 0) +
    (view === "new" ? 1 : 0) +
    (statusFilter !== "all" ? 1 : 0) +
    (createDateFilter !== "any" ? 1 : 0) +
    (missingOwnerOnly ? 1 : 0);

  const colSpan = 2 + visibleColumns.length;
  const displayTotal = visibleItems.length;

  const emptyMessage =
    view === "my" || view === "new"
      ? "No leads match the current filters."
      : "No leads yet.";

  return (
    <div className="pb-2">
      {error ? (
        <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <Panel className="flex min-h-[calc(100vh-7rem)] min-w-0 flex-1 flex-col overflow-hidden">
        <div className="flex flex-col gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="display text-[20px] font-medium tracking-tight text-text">
            Leads
          </h1>
          <div className="flex items-center gap-2">
            <div className="relative">
              <button
                type="button"
                aria-label="Actions"
                className="inline-flex h-9 w-9 items-center justify-center rounded-[6px] border border-line text-text-muted hover:bg-bg-muted"
                onClick={() => {
                  setActionsOpen((o) => !o);
                  setColumnsOpen(false);
                }}
              >
                <MoreHorizontal className="h-4 w-4" />
              </button>
              {actionsOpen ? (
                <div className="absolute right-0 z-30 mt-1 w-56 overflow-hidden rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow-md)]">
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      setDataQualityOpen(true);
                    }}
                  >
                    Data quality
                  </button>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      setColumnsOpen(true);
                    }}
                  >
                    Edit columns
                  </button>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted disabled:text-text-soft"
                    disabled={selected.size !== 1}
                    title={
                      selected.size === 1
                        ? "Open lead properties"
                        : "Select exactly one lead"
                    }
                    onClick={() => {
                      const id = Array.from(selected)[0];
                      setActionsOpen(false);
                      if (id) router.push(leadDetailPath(id, surface));
                    }}
                  >
                    Edit properties
                  </button>
                  <Link
                    href="/app/sales/sequences"
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    Enroll / sequences
                  </Link>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      setDuplicatesOpen(true);
                    }}
                  >
                    Manage duplicates
                  </button>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      onExport();
                    }}
                  >
                    Export CSV
                  </button>
                </div>
              ) : null}
            </div>
            <Button onClick={() => openCreate()}>
              <Plus className="h-4 w-4" />
              New lead
            </Button>
          </div>
        </div>

        <div className="px-3">
          <CrmViewTabs
            tabs={tabs}
            activeId={view}
            onChange={(id) => {
              if (id === "all" || id === "my" || id === "new") {
                navigate(id, layout);
              }
            }}
            onAdd={onAddView}
          />
        </div>

        <div className="space-y-3 px-5 py-3">
          <CrmToolbar
            search={search}
            onSearchChange={setSearch}
            onSearchSubmit={() => setAppliedSearch(search.trim())}
            viewType={viewType}
            onViewTypeChange={changeViewType}
            filterCount={filterCount}
            filtersPressed={filterCount > 0}
            onOpenSettings={() => setColumnsOpen((v) => !v)}
            actions={
              <>
                <Button
                  variant="secondary"
                  className="h-9"
                  onClick={() => onExport()}
                >
                  <Download className="h-4 w-4" />
                  Export
                </Button>
                <Button
                  variant="secondary"
                  className="h-9"
                  onClick={() => setColumnsOpen((v) => !v)}
                >
                  <Columns3 className="h-4 w-4" />
                  Edit columns
                </Button>
                <Button
                  variant="secondary"
                  className="h-9"
                  onClick={() => openCreate()}
                >
                  <Plus className="h-4 w-4" />
                  Lead
                </Button>
              </>
            }
            quickFilters={
              <>
                {view === "new" ? (
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                    onClick={() => navigate("all", layout)}
                    title="Clear new leads filter"
                  >
                    New leads (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
                  </button>
                ) : null}
                {view === "my" ? (
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                    onClick={() => navigate("all", layout)}
                    title="Clear lead owner filter"
                  >
                    Lead owner (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
                  </button>
                ) : view !== "new" ? (
                  <button
                    type="button"
                    className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                    onClick={() => navigate("my", layout)}
                  >
                    Lead owner
                  </button>
                ) : null}
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={statusFilter}
                  onChange={(e) =>
                    setStatusFilter(e.target.value as StatusFilter)
                  }
                >
                  <option value="all">Status: all</option>
                  {STATUS_OPTIONS.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={createDateFilter}
                  onChange={(e) =>
                    setCreateDateFilter(e.target.value as CreateDateFilter)
                  }
                >
                  <option value="any">Create date: any</option>
                  <option value="7d">Created last 7 days</option>
                  <option value="30d">Created last 30 days</option>
                  <option value="90d">Created last 90 days</option>
                </select>
                {view !== "my" ? (
                  <button
                    type="button"
                    className={`h-9 rounded-full border px-3 text-sm ${
                      missingOwnerOnly
                        ? "border-primary bg-primary-soft text-primary"
                        : "border-line-strong bg-white text-text-muted"
                    }`}
                    onClick={() => setMissingOwnerOnly((v) => !v)}
                  >
                    Missing owner
                  </button>
                ) : null}
              </>
            }
          />

          {columnsOpen ? (
            <div className="rounded-[8px] border border-line bg-bg-muted/40 p-3">
              <div className="mb-2 flex items-center justify-between">
                <p className="text-sm font-medium text-text">Edit columns</p>
                <button
                  type="button"
                  className="text-xs text-text-muted hover:text-text"
                  onClick={() => setColumnsOpen(false)}
                >
                  Close
                </button>
              </div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {LEAD_TABLE_COLUMNS.map((col) => (
                  <label
                    key={col.id}
                    className="inline-flex items-center gap-2 text-sm text-text"
                  >
                    <input
                      type="checkbox"
                      className="rounded-[4px]"
                      checked={columns[col.id]}
                      disabled={col.id === "title"}
                      onChange={(e) =>
                        persistColumns({
                          ...columns,
                          [col.id]: e.target.checked,
                        })
                      }
                    />
                    {col.label}
                  </label>
                ))}
              </div>
            </div>
          ) : null}

          {viewType === "table" && selected.size > 0 ? (
            <div className="flex flex-wrap items-center gap-2 rounded-[8px] border border-line bg-bg-muted/50 px-3 py-2">
              <span className="text-xs text-text-muted">
                {selected.size} selected
              </span>
              <select
                className="h-8 rounded-[6px] border border-line bg-white px-2 text-xs"
                value={bulkStatus}
                onChange={(e) => setBulkStatus(e.target.value)}
              >
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                disabled={busyBulk}
                onClick={() => void runBulkStatus()}
              >
                Change status
              </Button>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs text-alert"
                disabled={busyBulk}
                onClick={() => void runBulkDelete()}
              >
                Delete
              </Button>
              <Button
                variant="ghost"
                className="h-8 px-2.5 text-xs"
                onClick={() => setSelected(new Set())}
              >
                Clear
              </Button>
            </div>
          ) : null}
        </div>

        {viewType === "board" ? (
          <div className="min-h-0 flex-1 border-t border-line px-3 pt-3">
            <CrmBoard
              columns={boardColumns}
              getKey={(l) => l.id}
              onMove={(id, toColumnId) => void moveStatus(id, toColumnId)}
              renderCard={(lead) => {
                const contact = lead.contact_id
                  ? contactById.get(lead.contact_id)
                  : undefined;
                return (
                  <div>
                    <Link
                      href={leadDetailPath(lead.id, surface)}
                      className="text-sm font-bold text-text hover:underline"
                      onClick={(e) => e.stopPropagation()}
                      draggable={false}
                    >
                      {lead.title}
                    </Link>
                    <p className="mt-1 truncate text-xs text-text-muted">
                      {contact?.phone_e164 ||
                        contact?.email ||
                        sourceLabel(lead.source)}
                    </p>
                    <p className="mt-0.5 truncate text-xs text-text-soft">
                      {ownerLabel(lead)}
                    </p>
                    <div className="mt-2">
                      <StatusPill tone={statusTone(lead.status)}>
                        {lead.status}
                      </StatusPill>
                    </div>
                  </div>
                );
              }}
              renderColumnFooter={() => (
                <button
                  type="button"
                  className="w-full rounded-[6px] px-2 py-1.5 text-left text-xs font-medium text-info hover:bg-bg-muted"
                  onClick={() => openCreate()}
                >
                  + Lead
                </button>
              )}
            />
          </div>
        ) : (
          <div className="min-h-0 flex-1 overflow-x-auto border-t border-line">
            <table className="w-full min-w-[960px] text-left text-sm">
              <thead>
                <tr className="text-sm font-normal text-text-muted">
                  <th className="px-4 py-3">
                    <input
                      type="checkbox"
                      className="rounded-[4px]"
                      checked={
                        visibleItems.length > 0 &&
                        selected.size === visibleItems.length
                      }
                      onChange={() => {
                        if (selected.size === visibleItems.length)
                          setSelected(new Set());
                        else
                          setSelected(new Set(visibleItems.map((l) => l.id)));
                      }}
                      aria-label="Select all"
                    />
                  </th>
                  {visibleColumns.map((col) => (
                    <th key={col.id} className="px-4 py-3 font-normal">
                      {col.label}
                    </th>
                  ))}
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody>
                {visibleItems.map((lead) => (
                  <tr
                    key={lead.id}
                    className="border-t border-line hover:bg-bg-muted"
                  >
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        className="rounded-[4px]"
                        checked={selected.has(lead.id)}
                        onChange={() => {
                          setSelected((prev) => {
                            const next = new Set(prev);
                            if (next.has(lead.id)) next.delete(lead.id);
                            else next.add(lead.id);
                            return next;
                          });
                        }}
                        aria-label={`Select ${lead.title}`}
                      />
                    </td>
                    {visibleColumns.map((col) => (
                      <td key={col.id} className="px-4 py-3 text-text-muted">
                        {col.id === "title" ? (
                          <Link
                            href={leadDetailPath(lead.id, surface)}
                            className="font-medium text-info hover:underline"
                          >
                            {lead.title}
                          </Link>
                        ) : col.id === "status" ? (
                          <StatusPill tone={statusTone(lead.status)}>
                            {lead.status}
                          </StatusPill>
                        ) : (
                          cellValue(lead, col.id)
                        )}
                      </td>
                    ))}
                    <td className="relative px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          className="text-text-soft hover:text-alert"
                          aria-label={`Delete ${lead.title}`}
                          onClick={() => void onDeleteLead(lead.id, lead.title)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          className="inline-flex h-8 w-8 items-center justify-center rounded-[6px] text-text-soft hover:bg-bg-muted hover:text-text"
                          aria-label={`More actions for ${lead.title}`}
                          onClick={() =>
                            setRowMenuId((id) =>
                              id === lead.id ? null : lead.id,
                            )
                          }
                        >
                          <MoreHorizontal className="h-4 w-4" />
                        </button>
                      </div>
                      {rowMenuId === lead.id ? (
                        <div className="absolute right-4 z-20 mt-1 w-56 overflow-hidden rounded-[8px] border border-line bg-white py-1 text-left shadow-[var(--shadow-md)]">
                          <Link
                            href={leadDetailPath(lead.id, surface)}
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Edit properties
                          </Link>
                          <Link
                            href="/app/sales/sequences"
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Enroll in sequence
                          </Link>
                          <Link
                            href="/app/sales/queue"
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Add to prospecting queue
                          </Link>
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                            onClick={() => void qualifyLead(lead)}
                          >
                            Qualify
                          </button>
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-sm text-alert hover:bg-bg-muted"
                            onClick={() => {
                              setRowMenuId(null);
                              void onDeleteLead(lead.id, lead.title);
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))}
                {!visibleItems.length ? (
                  <tr>
                    <td
                      colSpan={colSpan}
                      className="px-4 py-10 text-center text-text-soft"
                    >
                      {emptyMessage}
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-auto flex items-center justify-between gap-3 border-t border-line px-4 py-2.5">
          <span className="inline-flex rounded-full bg-bg-muted px-3 py-1 text-xs text-text-muted">
            {displayTotal || total} lead
            {(displayTotal || total) === 1 ? "" : "s"}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              className="h-8 px-3 text-xs"
              onClick={() => void load()}
            >
              Refresh
            </Button>
            <Button
              variant="secondary"
              className="h-8 px-3 text-xs"
              onClick={() => onExport()}
            >
              <Download className="h-3.5 w-3.5" />
              Export
            </Button>
          </div>
        </div>
      </Panel>

      <CreateContactDrawer
        open={createOpen}
        onClose={closeCreate}
        onSubmit={onCreate}
        companies={companies}
        busy={busy}
        title="Create Lead"
        helperText="Start by entering the lead's name, email, or both."
      />

      {dataQualityOpen ? (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md rounded-[12px] border border-line bg-white p-5 shadow-[var(--shadow-md)]">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-text">
                  Data quality
                </h2>
                <p className="text-xs text-text-muted">
                  Gaps in the current Leads view (lite).
                </p>
              </div>
              <button
                type="button"
                className="text-text-soft hover:text-text"
                onClick={() => setDataQualityOpen(false)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <ul className="space-y-2 text-sm text-text">
              <li className="flex justify-between border-b border-line py-2">
                <span>Missing owner</span>
                <button
                  type="button"
                  className="font-medium text-info"
                  onClick={() => {
                    setMissingOwnerOnly(true);
                    setDataQualityOpen(false);
                  }}
                >
                  {dataQuality.missingOwner}
                </button>
              </li>
              <li className="flex justify-between border-b border-line py-2">
                <span>Missing company</span>
                <span className="font-medium">
                  {dataQuality.missingCompany}
                </span>
              </li>
              <li className="flex justify-between py-2">
                <span>Missing contact</span>
                <span className="font-medium">
                  {dataQuality.missingContact}
                </span>
              </li>
            </ul>
          </div>
        </div>
      ) : null}

      {duplicatesOpen ? (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md rounded-[12px] border border-line bg-white p-5 shadow-[var(--shadow-md)]">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-text">
                  Manage duplicates
                </h2>
                <p className="mt-1 text-sm text-text-muted">
                  Duplicate detection by title/contact is planned. Export CSV and
                  clean offline, or merge records from lead detail for now.
                </p>
              </div>
              <button
                type="button"
                className="text-text-soft hover:text-text"
                onClick={() => setDuplicatesOpen(false)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex justify-end gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  setDuplicatesOpen(false);
                  onExport();
                }}
              >
                Export CSV
              </Button>
              <Button onClick={() => setDuplicatesOpen(false)}>Close</Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}