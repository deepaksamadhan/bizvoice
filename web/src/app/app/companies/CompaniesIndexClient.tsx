"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ChevronDown,
  Columns3,
  Download,
  MoreHorizontal,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import {
  ConnectEmailBanner,
  CreateCompanyDrawer,
  CrmBoard,
  CrmToolbar,
  CrmViewTabs,
  ImportCompaniesDrawer,
  type CompanyFormValues,
  type CompanyOwnerOption,
  type CrmBoardColumn,
} from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  bulkCompanies,
  createCompany,
  deleteCompany,
  exportCompaniesCsv,
  listCompanies,
  updateCompany,
  type CompanyItem,
} from "@/lib/api/crm";
import { listMembers } from "@/lib/api/rbac";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  COMPANY_TABLE_COLUMNS,
  COMPANY_VIEW_LABELS,
  COMPANY_VIEWS,
  companiesViewPath,
  companyDetailPath,
  layoutToViewType,
  viewTypeToLayout,
  type CompaniesSurface,
  type CompanyColumnId,
  type CompanyLayoutId,
  type CompanyViewId,
} from "@/lib/crm/companiesPaths";

const COLUMNS_STORAGE_KEY = "bizvoice.companies.columns.v1";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const LIFECYCLE_COLUMNS = [
  { id: "subscriber", label: "Subscriber", tone: "blue" },
  { id: "lead", label: "Lead", tone: "orange" },
  { id: "marketing_qualified_lead", label: "Marketing Qualified Lead", tone: "green" },
  { id: "sales_qualified_lead", label: "Sales Qualified Lead", tone: "pink" },
  { id: "opportunity", label: "Opportunity", tone: "violet" },
  { id: "customer", label: "Customer", tone: "green" },
  { id: "evangelist", label: "Evangelist", tone: "blue" },
  { id: "other", label: "Other", tone: "orange" },
] as const;

function normalizeLifecycle(status: string | null | undefined): string {
  const s = (status || "lead").toLowerCase().replace(/\s+/g, "_");
  if (LIFECYCLE_COLUMNS.some((c) => c.id === s)) return s;
  return "other";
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

function defaultColumnState(): Record<CompanyColumnId, boolean> {
  return Object.fromEntries(
    COMPANY_TABLE_COLUMNS.map((c) => [c.id, c.defaultOn]),
  ) as Record<CompanyColumnId, boolean>;
}

function loadColumnState(): Record<CompanyColumnId, boolean> {
  if (typeof window === "undefined") return defaultColumnState();
  try {
    const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return defaultColumnState();
    const parsed = JSON.parse(raw) as Partial<Record<CompanyColumnId, boolean>>;
    return { ...defaultColumnState(), ...parsed };
  } catch {
    return defaultColumnState();
  }
}

type Props = {
  view: CompanyViewId;
  layout: CompanyLayoutId;
  surface?: CompaniesSurface;
};

type CreateDateFilter = "any" | "7d" | "30d" | "90d";

export function CompaniesIndexClient({
  view,
  layout,
  surface = "crm",
}: Props) {
  const { ready, tenantId, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const viewType = layoutToViewType(layout);
  const indexPath = companiesViewPath(view, layout, { surface });

  const [items, setItems] = useState<CompanyItem[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [lifecycleFilter, setLifecycleFilter] = useState("all");
  const [createDateFilter, setCreateDateFilter] =
    useState<CreateDateFilter>("any");
  const [missingOwnerOnly, setMissingOwnerOnly] = useState(false);
  const [missingDomainOnly, setMissingDomainOnly] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [createLifecycle, setCreateLifecycle] = useState<string | undefined>();
  const [importOpen, setImportOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [dataQualityOpen, setDataQualityOpen] = useState(false);
  const [duplicatesOpen, setDuplicatesOpen] = useState(false);
  const [rowMenuId, setRowMenuId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyBulk, setBusyBulk] = useState(false);
  const [sortBy, setSortBy] = useState<"name" | "created" | "updated">("name");
  const [bulkLifecycle, setBulkLifecycle] = useState("lead");
  const [owners, setOwners] = useState<CompanyOwnerOption[]>([]);
  const [columns, setColumns] =
    useState<Record<CompanyColumnId, boolean>>(defaultColumnState);

  useEffect(() => {
    setColumns(loadColumnState());
  }, []);

  useEffect(() => {
    if (searchParams.get("create") === "1") setCreateOpen(true);
  }, [searchParams]);

  const load = useCallback(async () => {
    try {
      const ownerFilter =
        view === "my" && user?.id
          ? { owner_user_id: user.id }
          : missingOwnerOnly
            ? { unassigned: true }
            : {};
      const recommendedFilter =
        view === "recommended" ? { recommended_only: true } : {};
      const [res, members] = await Promise.all([
        listCompanies({
          q: q || undefined,
          lifecycle_status:
            lifecycleFilter !== "all" ? lifecycleFilter : undefined,
          sort: sortBy,
          sort_dir: sortBy === "name" ? "asc" : "desc",
          limit: 500,
          ...ownerFilter,
          ...recommendedFilter,
        }),
        tenantId
          ? listMembers(tenantId).catch(() => ({ items: [] }))
          : Promise.resolve({ items: [] }),
      ]);
      let next = res.items ?? [];
      if (missingDomainOnly) {
        next = next.filter((c) => !c.domain);
      }
      if (createDateFilter !== "any") {
        const days =
          createDateFilter === "7d" ? 7 : createDateFilter === "30d" ? 30 : 90;
        const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
        next = next.filter((c) => {
          if (!c.created_at) return false;
          const t = new Date(c.created_at).getTime();
          return !Number.isNaN(t) && t >= cutoff;
        });
      }
      setItems(next);
      setTotal(res.total ?? next.length);
      setOwners(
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
      setError(errMessage(err, "Failed to load companies"));
    }
  }, [
    q,
    lifecycleFilter,
    sortBy,
    view,
    user?.id,
    tenantId,
    missingOwnerOnly,
    missingDomainOnly,
    createDateFilter,
  ]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const tabs = useMemo(
    () =>
      COMPANY_VIEWS.map((id) => ({
        id,
        label: COMPANY_VIEW_LABELS[id],
      })),
    [],
  );

  const boardColumns: CrmBoardColumn<CompanyItem>[] = useMemo(() => {
    return LIFECYCLE_COLUMNS.map((col) => ({
      id: col.id,
      label: col.label,
      tone: col.tone,
      items: items.filter(
        (c) => normalizeLifecycle(c.lifecycle_status) === col.id,
      ),
    }));
  }, [items]);

  const dataQuality = useMemo(() => {
    const missingOwner = items.filter((c) => !c.owner_user_id).length;
    const missingDomain = items.filter((c) => !c.domain).length;
    const missingPhone = items.filter((c) => !c.phone).length;
    const recommended = items.filter((c) => c.prospecting_recommended).length;
    const targets = items.filter((c) => c.target_account).length;
    return { missingOwner, missingDomain, missingPhone, recommended, targets };
  }, [items]);

  const visibleColumns = useMemo(
    () => COMPANY_TABLE_COLUMNS.filter((c) => columns[c.id]),
    [columns],
  );

  function persistColumns(next: Record<CompanyColumnId, boolean>) {
    setColumns(next);
    try {
      window.localStorage.setItem(COLUMNS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  function navigate(nextView: CompanyViewId, nextLayout: CompanyLayoutId) {
    const qs = searchParams.get("create") === "1" ? "?create=1" : "";
    router.replace(
      `${companiesViewPath(nextView, nextLayout, { surface })}${qs}`,
    );
  }

  function changeViewType(type: "table" | "board") {
    navigate(view, viewTypeToLayout(type));
  }

  function openCreate(lifecycle?: string) {
    setCreateLifecycle(lifecycle);
    setCreateOpen(true);
    setAddMenuOpen(false);
    router.replace(companiesViewPath(view, layout, { create: true, surface }));
  }

  function closeCreate() {
    setCreateOpen(false);
    setCreateLifecycle(undefined);
    router.replace(indexPath);
  }

  async function onCreate(
    values: CompanyFormValues,
    opts?: { addAnother?: boolean },
  ) {
    setBusy(true);
    try {
      await createCompany({
        name: values.name.trim() || null,
        domain: values.domain.trim() || null,
        owner_user_id: values.owner_user_id || null,
        industry: values.industry || null,
        company_type: values.company_type || null,
        city: values.city || null,
        state: values.state || null,
        postal_code: values.postal_code || null,
        number_of_employees: values.number_of_employees || null,
        lifecycle_status: values.lifecycle_status || "lead",
      });
      if (!opts?.addAnother) closeCreate();
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function moveLifecycle(id: string, lifecycle_status: string) {
    try {
      await updateCompany(id, { lifecycle_status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function runBulk(
    action:
      | "delete"
      | "change_lifecycle"
      | "assign"
      | "recommend"
      | "unrecommend"
      | "mark_target"
      | "unmark_target",
  ) {
    if (!selected.size) return;
    setBusyBulk(true);
    try {
      await bulkCompanies({
        action,
        ids: Array.from(selected),
        lifecycle_status:
          action === "change_lifecycle" ? bulkLifecycle : undefined,
        owner_user_id: action === "assign" ? user?.id ?? null : undefined,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk action failed"));
    } finally {
      setBusyBulk(false);
    }
  }

  async function toggleRecommend(c: CompanyItem) {
    setRowMenuId(null);
    try {
      await updateCompany(c.id, {
        prospecting_recommended: !c.prospecting_recommended,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function toggleTarget(c: CompanyItem) {
    setRowMenuId(null);
    try {
      await updateCompany(c.id, { target_account: !c.target_account });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function onExport() {
    try {
      const blob = await exportCompaniesCsv({
        q: q || undefined,
        lifecycle_status:
          lifecycleFilter !== "all" ? lifecycleFilter : undefined,
        owner_user_id: view === "my" && user?.id ? user.id : undefined,
        recommended_only: view === "recommended" ? true : undefined,
      });
      downloadBlob(blob, "companies-export.csv");
    } catch (err) {
      setError(errMessage(err, "Export failed"));
    }
  }

  function onAddView() {
    window.alert(
      "Custom company views are coming soon. Use All, My, or Prospecting Agent companies for now.",
    );
  }

  function ownerLabel(c: CompanyItem): string {
    if (!c.owner_user_id) return "No owner";
    if (user?.id && c.owner_user_id === user.id) return "You";
    const match = owners.find((o) => o.user_id === c.owner_user_id);
    return match?.label || "Assigned";
  }

  function cellValue(c: CompanyItem, col: CompanyColumnId): string {
    switch (col) {
      case "name":
        return c.name;
      case "owner":
        return ownerLabel(c);
      case "created":
        return formatWhen(c.created_at);
      case "phone":
        return c.phone || "—";
      case "last_activity":
        return formatWhen(c.updated_at);
      case "city":
        return c.city || "—";
      case "country":
        return c.country || "—";
      case "industry":
        return c.industry || "—";
      case "lifecycle":
        return (c.lifecycle_status || "—").replace(/_/g, " ");
      default:
        return "—";
    }
  }

  const emptyMessage =
    view === "recommended" || view === "my"
      ? "No companies match the current filters."
      : "No companies yet.";

  const filterCount =
    (view === "my" ? 1 : 0) +
    (view === "recommended" ? 1 : 0) +
    (lifecycleFilter !== "all" ? 1 : 0) +
    (createDateFilter !== "any" ? 1 : 0) +
    (missingOwnerOnly ? 1 : 0) +
    (missingDomainOnly ? 1 : 0);

  const colSpan = 2 + visibleColumns.length;

  return (
    <div className="pb-2">
      {error ? (
        <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex flex-col gap-4 xl:flex-row xl:items-start">
        <ConnectEmailBanner
          surface="companies"
          className="xl:sticky xl:top-4 xl:w-[340px] xl:shrink-0"
        />
        <Panel className="flex min-h-[calc(100vh-7rem)] min-w-0 flex-1 flex-col overflow-hidden">
          <div className="flex flex-col gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <h1 className="display text-[20px] font-medium tracking-tight text-text">
              Companies
            </h1>
            <div className="flex items-center gap-2">
              <div className="relative">
                <button
                  type="button"
                  aria-label="Actions"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-[6px] border border-line text-text-muted hover:bg-bg-muted"
                  onClick={() => {
                    setActionsOpen((o) => !o);
                    setAddMenuOpen(false);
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
                          ? "Open company properties"
                          : "Select exactly one company"
                      }
                      onClick={() => {
                        const id = Array.from(selected)[0];
                        setActionsOpen(false);
                        if (id) router.push(companyDetailPath(id, surface));
                      }}
                    >
                      Edit properties
                    </button>
                    <Link
                      href="/app/companies/restore"
                      className="block px-3 py-2 text-sm hover:bg-bg-muted"
                      onClick={() => setActionsOpen(false)}
                    >
                      Restore companies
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
                    <Link
                      href="/app/sales/target-accounts"
                      className="block px-3 py-2 text-sm hover:bg-bg-muted"
                      onClick={() => setActionsOpen(false)}
                    >
                      See Target Accounts
                    </Link>
                    <button
                      type="button"
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                      onClick={() => {
                        setActionsOpen(false);
                        void onExport();
                      }}
                    >
                      Export CSV
                    </button>
                  </div>
                ) : null}
              </div>
              <div className="relative">
                <Button
                  onClick={() => {
                    setAddMenuOpen((v) => !v);
                    setActionsOpen(false);
                    setColumnsOpen(false);
                  }}
                >
                  <Plus className="h-4 w-4" />
                  Add companies
                  <ChevronDown className="h-3.5 w-3.5 opacity-80" />
                </Button>
                {addMenuOpen ? (
                  <div className="absolute right-0 z-30 mt-1 w-44 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
                    <button
                      type="button"
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                      onClick={() => openCreate()}
                    >
                      Create new
                    </button>
                    <button
                      type="button"
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                      onClick={() => {
                        setAddMenuOpen(false);
                        setImportOpen(true);
                      }}
                    >
                      Import
                    </button>
                  </div>
                ) : null}
              </div>
            </div>
          </div>

          <div className="px-3">
            <CrmViewTabs
              tabs={tabs}
              activeId={view}
              onChange={(id) => {
                if (
                  id === "all" ||
                  id === "my" ||
                  id === "recommended"
                ) {
                  navigate(id, layout);
                }
              }}
              onAdd={onAddView}
            />
          </div>

          <div className="space-y-3 px-5 py-3">
            <CrmToolbar
              search={q}
              onSearchChange={setQ}
              onSearchSubmit={() => void load()}
              viewType={viewType}
              onViewTypeChange={changeViewType}
              filterCount={filterCount}
              filtersPressed={filterCount > 0}
              onOpenSettings={() => setColumnsOpen((v) => !v)}
              onOpenSort={() =>
                setSortBy((s) =>
                  s === "name" ? "created" : s === "created" ? "updated" : "name",
                )
              }
              sortLabel={sortBy}
              actions={
                <Button
                  variant="secondary"
                  className="h-9"
                  onClick={() => setColumnsOpen((v) => !v)}
                >
                  <Columns3 className="h-4 w-4" />
                  Edit columns
                </Button>
              }
              quickFilters={
                <>
                  {view === "recommended" ? (
                    <button
                      type="button"
                      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                      onClick={() => navigate("all", layout)}
                      title="Clear Prospecting Agent filter"
                    >
                      Prospecting Agent (1)
                      <X className="h-3.5 w-3.5 text-text-soft" />
                    </button>
                  ) : null}
                  {view === "my" ? (
                    <button
                      type="button"
                      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                      onClick={() => navigate("all", layout)}
                      title="Clear Company owner filter"
                    >
                      Company owner (1)
                      <X className="h-3.5 w-3.5 text-text-soft" />
                    </button>
                  ) : view !== "recommended" ? (
                    <button
                      type="button"
                      className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                      onClick={() => navigate("my", layout)}
                    >
                      Company owner
                    </button>
                  ) : null}
                  <select
                    className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                    value={lifecycleFilter}
                    onChange={(e) => setLifecycleFilter(e.target.value)}
                  >
                    <option value="all">Lifecycle: all</option>
                    {LIFECYCLE_COLUMNS.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label}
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
                  <button
                    type="button"
                    className={`h-9 rounded-full border px-3 text-sm ${
                      missingDomainOnly
                        ? "border-primary bg-primary-soft text-primary"
                        : "border-line-strong bg-white text-text-muted"
                    }`}
                    onClick={() => setMissingDomainOnly((v) => !v)}
                  >
                    Missing domain
                  </button>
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
                  {COMPANY_TABLE_COLUMNS.map((col) => (
                    <label
                      key={col.id}
                      className="inline-flex items-center gap-2 text-sm text-text"
                    >
                      <input
                        type="checkbox"
                        className="rounded-[4px]"
                        checked={columns[col.id]}
                        disabled={col.id === "name"}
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

            {selected.size > 0 ? (
              <div className="flex flex-wrap items-center gap-2 rounded-[8px] border border-line bg-bg-muted/50 px-3 py-2">
                <span className="text-xs text-text-muted">
                  {selected.size} selected
                </span>
                <Button
                  variant="secondary"
                  className="h-8 px-2.5 text-xs"
                  disabled={busyBulk}
                  onClick={() => void runBulk("assign")}
                >
                  Assign to me
                </Button>
                <select
                  className="h-8 rounded-[6px] border border-line bg-white px-2 text-xs"
                  value={bulkLifecycle}
                  onChange={(e) => setBulkLifecycle(e.target.value)}
                >
                  {LIFECYCLE_COLUMNS.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <Button
                  variant="secondary"
                  className="h-8 px-2.5 text-xs"
                  disabled={busyBulk}
                  onClick={() => void runBulk("change_lifecycle")}
                >
                  Change lifecycle
                </Button>
                {view === "recommended" ? (
                  <Button
                    variant="secondary"
                    className="h-8 px-2.5 text-xs"
                    disabled={busyBulk}
                    onClick={() => void runBulk("unrecommend")}
                  >
                    Remove from Prospecting Agent
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    className="h-8 px-2.5 text-xs"
                    disabled={busyBulk}
                    onClick={() => void runBulk("recommend")}
                  >
                    Add to Prospecting Agent
                  </Button>
                )}
                <Button
                  variant="secondary"
                  className="h-8 px-2.5 text-xs"
                  disabled={busyBulk}
                  onClick={() => void runBulk("mark_target")}
                >
                  Mark Target Account
                </Button>
                <Button
                  variant="secondary"
                  className="h-8 px-2.5 text-xs"
                  disabled={busyBulk}
                  onClick={() => void runBulk("unmark_target")}
                >
                  Unmark Target
                </Button>
                <Button
                  variant="secondary"
                  className="h-8 px-2.5 text-xs text-alert"
                  disabled={busyBulk}
                  onClick={() => void runBulk("delete")}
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

          {viewType === "table" ? (
            <div className="min-h-0 flex-1 overflow-x-auto border-t border-line">
              <table className="w-full min-w-[960px] text-left text-sm">
                <thead>
                  <tr className="text-sm font-normal text-text-muted">
                    <th className="px-4 py-3">
                      <input
                        type="checkbox"
                        className="rounded-[4px]"
                        checked={
                          items.length > 0 && selected.size === items.length
                        }
                        onChange={() => {
                          if (selected.size === items.length)
                            setSelected(new Set());
                          else setSelected(new Set(items.map((c) => c.id)));
                        }}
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
                  {items.map((c) => (
                    <tr
                      key={c.id}
                      className="border-t border-line hover:bg-bg-muted"
                    >
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          className="rounded-[4px]"
                          checked={selected.has(c.id)}
                          onChange={() => {
                            setSelected((prev) => {
                              const next = new Set(prev);
                              if (next.has(c.id)) next.delete(c.id);
                              else next.add(c.id);
                              return next;
                            });
                          }}
                        />
                      </td>
                      {visibleColumns.map((col) => (
                        <td key={col.id} className="px-4 py-3 text-text-muted">
                          {col.id === "name" ? (
                            <div>
                              <Link
                                href={companyDetailPath(c.id, surface)}
                                className="font-medium text-info hover:underline"
                              >
                                {c.name}
                              </Link>
                              {c.domain ? (
                                <p className="text-xs text-text-soft">
                                  {c.domain}
                                </p>
                              ) : null}
                              <div className="mt-1 flex flex-wrap gap-1">
                                {c.prospecting_recommended ? (
                                  <span className="rounded-full bg-primary-soft px-1.5 py-0.5 text-[10px] font-medium text-primary">
                                    Prospecting Agent
                                  </span>
                                ) : null}
                                {c.target_account ? (
                                  <span className="rounded-full bg-bg-muted px-1.5 py-0.5 text-[10px] font-medium text-text-muted">
                                    Target Account
                                  </span>
                                ) : null}
                              </div>
                            </div>
                          ) : (
                            cellValue(c, col.id)
                          )}
                        </td>
                      ))}
                      <td className="relative px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            className="text-text-soft hover:text-alert"
                            aria-label={`Delete ${c.name}`}
                            onClick={() =>
                              void deleteCompany(c.id)
                                .then(load)
                                .catch((err) =>
                                  setError(errMessage(err, "Delete failed")),
                                )
                            }
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            className="inline-flex h-8 w-8 items-center justify-center rounded-[6px] text-text-soft hover:bg-bg-muted hover:text-text"
                            aria-label={`More actions for ${c.name}`}
                            onClick={() =>
                              setRowMenuId((id) => (id === c.id ? null : c.id))
                            }
                          >
                            <MoreHorizontal className="h-4 w-4" />
                          </button>
                        </div>
                        {rowMenuId === c.id ? (
                          <div className="absolute right-4 z-20 mt-1 w-56 overflow-hidden rounded-[8px] border border-line bg-white py-1 text-left shadow-[var(--shadow-md)]">
                            <button
                              type="button"
                              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              onClick={() => void toggleRecommend(c)}
                            >
                              {c.prospecting_recommended
                                ? "Remove from Prospecting Agent"
                                : "Add to Prospecting Agent"}
                            </button>
                            <button
                              type="button"
                              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              onClick={() => void toggleTarget(c)}
                            >
                              {c.target_account
                                ? "Unmark Target Account"
                                : "Mark as Target Account"}
                            </button>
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
                            <Link
                              href="/app/sales/target-accounts"
                              className="block px-3 py-2 text-sm hover:bg-bg-muted"
                              onClick={() => setRowMenuId(null)}
                            >
                              See Target Accounts
                            </Link>
                            <Link
                              href={companyDetailPath(c.id, surface)}
                              className="block px-3 py-2 text-sm hover:bg-bg-muted"
                              onClick={() => setRowMenuId(null)}
                            >
                              Edit properties
                            </Link>
                          </div>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                  {!items.length ? (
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
          ) : (
            <div className="min-h-0 flex-1 border-t border-line px-3 pt-3">
              <CrmBoard
                columns={boardColumns}
                getKey={(c) => c.id}
                onMove={(id, toColumnId) => void moveLifecycle(id, toColumnId)}
                renderCard={(c) => (
                  <div>
                    <Link
                      href={companyDetailPath(c.id, surface)}
                      className="font-semibold text-text hover:underline"
                      onClick={(e) => e.stopPropagation()}
                      draggable={false}
                    >
                      {c.name}
                    </Link>
                    <p className="mt-1 truncate text-xs text-text-muted">
                      {c.domain || c.industry || "—"}
                    </p>
                    <p className="mt-0.5 truncate text-xs text-text-soft">
                      {ownerLabel(c)}
                    </p>
                    {c.prospecting_recommended || c.target_account ? (
                      <p className="mt-1 text-[10px] text-primary">
                        {[
                          c.prospecting_recommended ? "Agent" : null,
                          c.target_account ? "Target" : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    ) : null}
                  </div>
                )}
                renderColumnFooter={(col) => (
                  <button
                    type="button"
                    className="w-full rounded-[6px] px-2 py-1.5 text-left text-xs font-medium text-info hover:bg-bg-muted"
                    onClick={() => openCreate(col.id)}
                  >
                    + Company
                  </button>
                )}
              />
            </div>
          )}

          <div className="mt-auto flex items-center justify-between gap-3 border-t border-line px-4 py-2.5">
            <span className="inline-flex rounded-full bg-bg-muted px-3 py-1 text-xs text-text-muted">
              {total || items.length} companies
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
                onClick={() => void onExport()}
              >
                <Download className="h-3.5 w-3.5" />
                Export
              </Button>
            </div>
          </div>
        </Panel>
      </div>

      <CreateCompanyDrawer
        open={createOpen}
        onClose={closeCreate}
        onSubmit={onCreate}
        busy={busy}
        defaultLifecycle={createLifecycle}
        owners={owners}
        defaultOwnerId={user?.id}
      />

      <ImportCompaniesDrawer
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={() => void load()}
        onError={setError}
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
                  Gaps in the current Companies view (lite).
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
                <span>Missing domain</span>
                <button
                  type="button"
                  className="font-medium text-info"
                  onClick={() => {
                    setMissingDomainOnly(true);
                    setDataQualityOpen(false);
                  }}
                >
                  {dataQuality.missingDomain}
                </button>
              </li>
              <li className="flex justify-between border-b border-line py-2">
                <span>Missing phone</span>
                <span className="font-medium">{dataQuality.missingPhone}</span>
              </li>
              <li className="flex justify-between border-b border-line py-2">
                <span>Prospecting Agent</span>
                <span className="font-medium">{dataQuality.recommended}</span>
              </li>
              <li className="flex justify-between py-2">
                <span>Target Accounts</span>
                <Link
                  href="/app/sales/target-accounts"
                  className="font-medium text-info"
                  onClick={() => setDataQualityOpen(false)}
                >
                  {dataQuality.targets}
                </Link>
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
                  Duplicate detection by domain/name is planned. Export CSV and
                  clean offline, or merge records from company detail for now.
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
                  void onExport();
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
