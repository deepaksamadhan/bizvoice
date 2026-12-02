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
  CreateDealDrawer,
  CrmBoard,
  CrmToolbar,
  CrmViewTabs,
  ImportDealsDrawer,
  type CrmBoardColumn,
} from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { listTenantMembers, type TenantMember } from "@/lib/api/crm";
import {
  bulkDeals,
  deleteDeal,
  exportDealsCsv,
  listDeals,
  listPipelines,
  moveDealStage,
  weightedDealAmount,
  type DealItem,
  type PipelineItem,
  type PipelineStage,
} from "@/lib/api/sales";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  DEAL_TABLE_COLUMNS,
  DEAL_VIEW_LABELS,
  DEAL_VIEWS,
  dealDetailPath,
  dealsViewPath,
  dealViewTypeToLayout,
  layoutToDealViewType,
  type DealColumnId,
  type DealLayoutId,
  type DealsSurface,
  type DealViewId,
} from "@/lib/crm/dealsPaths";

const COLUMNS_STORAGE_KEY = "bizvoice.deals.columns.v1";
const STAGE_TONES = ["blue", "orange", "violet", "green", "pink", "slate"] as const;

type Props = {
  view: DealViewId;
  layout: DealLayoutId;
  surface?: DealsSurface;
};

type CreateDateFilter = "any" | "7d" | "30d" | "90d";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function formatMoney(amount: number, currency = "USD"): string {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(0)}`;
  }
}

function closeLabel(iso: string | null): string {
  if (!iso) return "No close date";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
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

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function defaultColumnState(): Record<DealColumnId, boolean> {
  return Object.fromEntries(
    DEAL_TABLE_COLUMNS.map((c) => [c.id, c.defaultOn]),
  ) as Record<DealColumnId, boolean>;
}

function loadColumnState(): Record<DealColumnId, boolean> {
  if (typeof window === "undefined") return defaultColumnState();
  try {
    const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return defaultColumnState();
    const parsed = JSON.parse(raw) as Partial<Record<DealColumnId, boolean>>;
    return { ...defaultColumnState(), ...parsed, name: true };
  } catch {
    return defaultColumnState();
  }
}

export function DealsIndexClient({
  view,
  layout,
  surface = "crm",
}: Props) {
  const { ready, tenantId, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const viewType = layoutToDealViewType(layout);
  const indexPath = dealsViewPath(view, layout, { surface });

  const [pipelines, setPipelines] = useState<PipelineItem[]>([]);
  const [pipelineId, setPipelineId] = useState("");
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [total, setTotal] = useState(0);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [moving, setMoving] = useState(false);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [createDateFilter, setCreateDateFilter] =
    useState<CreateDateFilter>("any");
  const [missingOwnerOnly, setMissingOwnerOnly] = useState(false);
  const [missingAmountOnly, setMissingAmountOnly] = useState(false);
  const [missingCloseDateOnly, setMissingCloseDateOnly] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerStageId, setDrawerStageId] = useState<string | undefined>();
  const [importOpen, setImportOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [dataQualityOpen, setDataQualityOpen] = useState(false);
  const [duplicatesOpen, setDuplicatesOpen] = useState(false);
  const [rowMenuId, setRowMenuId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkStageId, setBulkStageId] = useState("");
  const [bulkOwnerId, setBulkOwnerId] = useState("");
  const [busyBulk, setBusyBulk] = useState(false);
  const [columns, setColumns] =
    useState<Record<DealColumnId, boolean>>(defaultColumnState);

  useEffect(() => {
    setColumns(loadColumnState());
  }, []);

  useEffect(() => {
    if (searchParams.get("create") === "1") setDrawerOpen(true);
  }, [searchParams]);

  const selected = useMemo(
    () => pipelines.find((p) => p.id === pipelineId) ?? pipelines[0] ?? null,
    [pipelines, pipelineId],
  );

  const stages = useMemo(
    () =>
      [...(selected?.stages ?? [])].sort((a, b) => a.position - b.position),
    [selected],
  );

  const stageById = useMemo(() => {
    const map = new Map<string, PipelineStage>();
    for (const s of stages) map.set(s.id, s);
    return map;
  }, [stages]);

  const load = useCallback(async () => {
    try {
      const pipes = await listPipelines();
      const pipeItems = pipes.items ?? [];
      setPipelines(pipeItems);
      const activeId =
        pipelineId && pipeItems.some((p) => p.id === pipelineId)
          ? pipelineId
          : pipeItems.find((p) => p.is_default)?.id || pipeItems[0]?.id || "";
      setPipelineId(activeId);
      if (activeId) {
        const body = await listDeals({
          pipeline_id: activeId,
          q: appliedSearch || undefined,
          owner_user_id:
            view === "my" && user?.id ? user.id : undefined,
          status: view === "open" ? "open" : undefined,
          sort: "updated",
          sort_dir: "desc",
        });
        let next = body.items ?? [];
        if (view === "open") {
          next = next.filter((d) => d.status === "open");
        }
        setDeals(next);
        setTotal(body.total ?? next.length);
        setSelectedIds(new Set());
      } else {
        setDeals([]);
        setTotal(0);
      }
      setError(null);
    } catch (err) {
      setDeals([]);
      setTotal(0);
      setError(errMessage(err, "Failed to load deals"));
    }
  }, [pipelineId, appliedSearch, view, user?.id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void listTenantMembers(tenantId)
      .then((res) => setMembers(res.items ?? []))
      .catch(() => setMembers([]));
  }, [ready, tenantId]);

  const visibleDeals = useMemo(() => {
    let next = deals;
    if (createDateFilter !== "any") {
      const days =
        createDateFilter === "7d" ? 7 : createDateFilter === "30d" ? 30 : 90;
      const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
      next = next.filter((d) => {
        if (!d.created_at) return false;
        const t = new Date(d.created_at).getTime();
        return !Number.isNaN(t) && t >= cutoff;
      });
    }
    if (missingOwnerOnly) {
      next = next.filter((d) => !d.owner_user_id);
    }
    if (missingAmountOnly) {
      next = next.filter((d) => d.amount == null);
    }
    if (missingCloseDateOnly) {
      next = next.filter((d) => !d.expected_close_date);
    }
    return next;
  }, [
    deals,
    createDateFilter,
    missingOwnerOnly,
    missingAmountOnly,
    missingCloseDateOnly,
  ]);

  const tabs = useMemo(
    () =>
      DEAL_VIEWS.map((id) => ({
        id,
        label: DEAL_VIEW_LABELS[id],
      })),
    [],
  );

  const boardColumns: CrmBoardColumn<DealItem>[] = useMemo(
    () =>
      stages.map((stage, i) => ({
        id: stage.id,
        label: stage.name,
        tone: STAGE_TONES[i % STAGE_TONES.length],
        items: visibleDeals.filter((d) => d.stage_id === stage.id),
      })),
    [stages, visibleDeals],
  );

  const dataQuality = useMemo(() => {
    const missingOwner = deals.filter((d) => !d.owner_user_id).length;
    const missingAmount = deals.filter((d) => d.amount == null).length;
    const missingCloseDate = deals.filter(
      (d) => !d.expected_close_date,
    ).length;
    return { missingOwner, missingAmount, missingCloseDate };
  }, [deals]);

  const visibleColumns = useMemo(
    () => DEAL_TABLE_COLUMNS.filter((c) => columns[c.id]),
    [columns],
  );

  function persistColumns(next: Record<DealColumnId, boolean>) {
    const withName = { ...next, name: true };
    setColumns(withName);
    try {
      window.localStorage.setItem(
        COLUMNS_STORAGE_KEY,
        JSON.stringify(withName),
      );
    } catch {
      /* ignore */
    }
  }

  function navigate(nextView: DealViewId, nextLayout: DealLayoutId) {
    const qs = searchParams.get("create") === "1" ? "?create=1" : "";
    router.replace(`${dealsViewPath(nextView, nextLayout, { surface })}${qs}`);
  }

  function changeViewType(type: "table" | "board") {
    navigate(view, dealViewTypeToLayout(type));
  }

  function openCreate(stageId?: string) {
    setDrawerStageId(stageId);
    setDrawerOpen(true);
    setAddMenuOpen(false);
    router.replace(dealsViewPath(view, layout, { create: true, surface }));
  }

  function closeCreate() {
    setDrawerOpen(false);
    setDrawerStageId(undefined);
    router.replace(indexPath);
  }

  function ownerLabel(deal: DealItem): string {
    if (!deal.owner_user_id) return "No owner";
    if (user?.id && deal.owner_user_id === user.id) return "You";
    const match = members.find((m) => m.user_id === deal.owner_user_id);
    return match?.full_name || match?.email || "Assigned";
  }

  function cellValue(deal: DealItem, col: DealColumnId): string {
    switch (col) {
      case "name":
        return deal.name;
      case "stage":
        return stageById.get(deal.stage_id)?.name || "—";
      case "amount":
        return deal.amount != null
          ? formatMoney(deal.amount, deal.currency)
          : "—";
      case "close":
        return closeLabel(deal.expected_close_date);
      case "owner":
        return ownerLabel(deal);
      case "last_activity":
        return formatWhen(deal.updated_at);
      case "type":
        return deal.deal_type || "—";
      case "priority":
        return deal.priority || "—";
      case "created":
        return formatWhen(deal.created_at);
      default:
        return "—";
    }
  }

  async function onMove(dealId: string, toStageId: string) {
    setMoving(true);
    try {
      await moveDealStage(dealId, toStageId);
      await load();
    } catch (err) {
      setError(errMessage(err, "Move failed"));
    } finally {
      setMoving(false);
    }
  }

  function toggleSelect(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleSelectAll() {
    if (selectedIds.size === visibleDeals.length)
      setSelectedIds(new Set());
    else setSelectedIds(new Set(visibleDeals.map((d) => d.id)));
  }

  async function runBulk(action: "delete" | "change_stage" | "assign") {
    if (!selectedIds.size) return;
    setBusyBulk(true);
    try {
      await bulkDeals({
        action,
        ids: Array.from(selectedIds),
        stage_id: action === "change_stage" ? bulkStageId || null : null,
        owner_user_id:
          action === "assign" ? bulkOwnerId || null : undefined,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk action failed"));
    } finally {
      setBusyBulk(false);
    }
  }

  async function onExport() {
    try {
      const blob = await exportDealsCsv({
        pipeline_id: selected?.id,
        q: appliedSearch || undefined,
        owner_user_id:
          view === "my" && user?.id ? user.id : undefined,
      });
      downloadBlob(blob, "deals-export.csv");
    } catch (err) {
      setError(errMessage(err, "Export failed"));
    }
  }

  function columnTotals(col: CrmBoardColumn<DealItem>) {
    const stage = stageById.get(col.id);
    const probability = stage?.probability ?? 0;
    const currency = col.items[0]?.currency || "USD";
    const totalAmount = col.items.reduce(
      (sum, d) => sum + (d.amount ?? 0),
      0,
    );
    const weighted = col.items.reduce(
      (sum, d) => sum + weightedDealAmount(d.amount, probability),
      0,
    );
    return { totalAmount, weighted, probability, currency };
  }

  function onAddView() {
    window.alert(
      "Custom deal views are coming soon. Use All, My, or Open deals for now.",
    );
  }

  const filterCount =
    (view === "my" ? 1 : 0) +
    (view === "open" ? 1 : 0) +
    (createDateFilter !== "any" ? 1 : 0) +
    (missingOwnerOnly ? 1 : 0) +
    (missingAmountOnly ? 1 : 0) +
    (missingCloseDateOnly ? 1 : 0);

  const colSpan = 2 + visibleColumns.length;
  const displayTotal = visibleDeals.length;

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
            Deals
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
                    disabled={selectedIds.size !== 1}
                    title={
                      selectedIds.size === 1
                        ? "Open deal properties"
                        : "Select exactly one deal"
                    }
                    onClick={() => {
                      const id = Array.from(selectedIds)[0];
                      setActionsOpen(false);
                      if (id) router.push(dealDetailPath(id, surface));
                    }}
                  >
                    Edit properties
                  </button>
                  <Link
                    href="/app/pipelines"
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    Edit pipelines
                  </Link>
                  <Link
                    href="/app/deals/restore"
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    Restore deals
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
                Add deals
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
                id === "open"
              ) {
                navigate(id, layout);
              }
            }}
            onAdd={onAddView}
          />
        </div>

        <div className="space-y-3 px-5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
              value={selected?.id || ""}
              onChange={(e) => setPipelineId(e.target.value)}
            >
              {pipelines.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.is_default ? " (default)" : ""}
                </option>
              ))}
            </select>
            <StatusPill tone="info">
              {displayTotal} deal{displayTotal === 1 ? "" : "s"}
            </StatusPill>
          </div>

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
                  onClick={() => void onExport()}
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
                <Button variant="secondary" className="h-9" onClick={() => openCreate()}>
                  <Plus className="h-4 w-4" />
                  Deal
                </Button>
              </>
            }
            quickFilters={
              <>
                {view === "open" ? (
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                    onClick={() => navigate("all", layout)}
                    title="Clear open deals filter"
                  >
                    Open deals (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
                  </button>
                ) : null}
                {view === "my" ? (
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                    onClick={() => navigate("all", layout)}
                    title="Clear deal owner filter"
                  >
                    Deal owner (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
                  </button>
                ) : view !== "open" ? (
                  <button
                    type="button"
                    className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                    onClick={() => navigate("my", layout)}
                  >
                    Deal owner
                  </button>
                ) : null}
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
                    missingAmountOnly
                      ? "border-primary bg-primary-soft text-primary"
                      : "border-line-strong bg-white text-text-muted"
                  }`}
                  onClick={() => setMissingAmountOnly((v) => !v)}
                >
                  Missing amount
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
                {DEAL_TABLE_COLUMNS.map((col) => (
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

          {viewType === "table" && selectedIds.size > 0 ? (
            <div className="flex flex-wrap items-center gap-2 rounded-[8px] border border-line bg-bg-muted/50 px-3 py-2">
              <span className="text-xs text-text-muted">
                {selectedIds.size} selected
              </span>
              <select
                className="h-8 rounded-[6px] border border-line bg-white px-2 text-xs"
                value={bulkStageId}
                onChange={(e) => setBulkStageId(e.target.value)}
              >
                <option value="">Change stage…</option>
                {stages.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                disabled={busyBulk || !bulkStageId}
                onClick={() => void runBulk("change_stage")}
              >
                Apply stage
              </Button>
              <select
                className="h-8 rounded-[6px] border border-line bg-white px-2 text-xs"
                value={bulkOwnerId}
                onChange={(e) => setBulkOwnerId(e.target.value)}
              >
                <option value="">Assign owner…</option>
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.full_name || m.email}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                disabled={busyBulk}
                onClick={() => void runBulk("assign")}
              >
                Assign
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
                onClick={() => setSelectedIds(new Set())}
              >
                Clear
              </Button>
            </div>
          ) : null}
        </div>

        {viewType === "board" ? (
          <div className="min-h-0 flex-1 border-t border-line px-3 pt-3">
            {stages.length ? (
              <CrmBoard
                columns={boardColumns}
                getKey={(d) => d.id}
                emptyLabel="Empty"
                moveDisabled={moving}
                onMove={(id, toColumnId) => void onMove(id, toColumnId)}
                renderCard={(deal) => (
                  <div>
                    <Link
                      href={dealDetailPath(deal.id, surface)}
                      className="text-sm font-bold text-text hover:underline"
                      onClick={(e) => e.stopPropagation()}
                      draggable={false}
                    >
                      {deal.name}
                    </Link>
                    <div className="mt-1 text-xs text-text-muted">
                      {deal.amount != null
                        ? formatMoney(deal.amount, deal.currency)
                        : "No amount"}
                    </div>
                    <div className="mt-0.5 text-[11px] text-text-soft">
                      {closeLabel(deal.expected_close_date)}
                    </div>
                    <button
                      type="button"
                      className="mt-2 text-[11px] font-bold text-rose-600 hover:underline"
                      onClick={(e) => {
                        e.stopPropagation();
                        void deleteDeal(deal.id)
                          .then(load)
                          .catch((err) =>
                            setError(errMessage(err, "Delete failed")),
                          );
                      }}
                    >
                      Delete
                    </button>
                  </div>
                )}
                renderColumnFooter={(col) => {
                  const { totalAmount, weighted, probability, currency } =
                    columnTotals(col);
                  const stage = stageById.get(col.id);
                  const canAdd = !(
                    stage?.is_closed_won || stage?.is_closed_lost
                  );
                  return (
                    <div className="space-y-2 text-[11px] text-text-muted">
                      <div className="flex justify-between gap-2">
                        <span>{formatMoney(totalAmount, currency)}</span>
                        <span>Total amount</span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span>
                          {formatMoney(weighted, currency)} ({probability}%)
                        </span>
                        <span>Weighted</span>
                      </div>
                      {canAdd ? (
                        <button
                          type="button"
                          className="flex w-full items-center justify-center gap-1 rounded-[6px] border border-dashed border-line py-1.5 text-xs text-text hover:border-primary hover:text-primary"
                          onClick={() => openCreate(col.id)}
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Deal
                        </button>
                      ) : null}
                    </div>
                  );
                }}
              />
            ) : (
              <p className="text-sm text-text-muted">
                No pipeline stages yet. Configure stages under Pipelines.
              </p>
            )}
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
                        visibleDeals.length > 0 &&
                        selectedIds.size === visibleDeals.length
                      }
                      onChange={toggleSelectAll}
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
                {visibleDeals.map((deal) => (
                  <tr
                    key={deal.id}
                    className="border-t border-line hover:bg-bg-muted"
                  >
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        className="rounded-[4px]"
                        checked={selectedIds.has(deal.id)}
                        onChange={() => toggleSelect(deal.id)}
                        aria-label={`Select ${deal.name}`}
                      />
                    </td>
                    {visibleColumns.map((col) => (
                      <td key={col.id} className="px-4 py-3 text-text-muted">
                        {col.id === "name" ? (
                          <Link
                            href={dealDetailPath(deal.id, surface)}
                            className="font-medium text-info hover:underline"
                          >
                            {deal.name}
                          </Link>
                        ) : (
                          cellValue(deal, col.id)
                        )}
                      </td>
                    ))}
                    <td className="relative px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          className="text-text-soft hover:text-alert"
                          aria-label={`Delete ${deal.name}`}
                          onClick={() =>
                            void deleteDeal(deal.id)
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
                          aria-label={`More actions for ${deal.name}`}
                          onClick={() =>
                            setRowMenuId((id) =>
                              id === deal.id ? null : deal.id,
                            )
                          }
                        >
                          <MoreHorizontal className="h-4 w-4" />
                        </button>
                      </div>
                      {rowMenuId === deal.id ? (
                        <div className="absolute right-4 z-20 mt-1 w-56 overflow-hidden rounded-[8px] border border-line bg-white py-1 text-left shadow-[var(--shadow-md)]">
                          <Link
                            href={dealDetailPath(deal.id, surface)}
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
                            className="block w-full px-3 py-2 text-left text-sm text-alert hover:bg-bg-muted"
                            onClick={() =>
                              void deleteDeal(deal.id)
                                .then(() => {
                                  setRowMenuId(null);
                                  return load();
                                })
                                .catch((err) =>
                                  setError(errMessage(err, "Delete failed")),
                                )
                            }
                          >
                            Delete
                          </button>
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))}
                {!visibleDeals.length ? (
                  <tr>
                    <td
                      colSpan={colSpan}
                      className="px-4 py-10 text-center text-text-soft"
                    >
                      No deals in this view
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-auto flex items-center justify-between gap-3 border-t border-line px-4 py-2.5">
          <span className="inline-flex rounded-full bg-bg-muted px-3 py-1 text-xs text-text-muted">
            {displayTotal || total} deal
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
              onClick={() => void onExport()}
            >
              <Download className="h-3.5 w-3.5" />
              Export
            </Button>
          </div>
        </div>
      </Panel>

      <CreateDealDrawer
        open={drawerOpen}
        onClose={closeCreate}
        onCreated={load}
        pipelines={pipelines}
        tenantId={tenantId}
        currentUserId={user?.id}
        initialPipelineId={selected?.id}
        initialStageId={drawerStageId}
      />

      <ImportDealsDrawer
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={() => {
          void load();
        }}
        onError={(msg) => setError(msg)}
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
                  Gaps in the current pipeline view (lite).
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
                <span>Missing amount</span>
                <button
                  type="button"
                  className="font-medium text-info"
                  onClick={() => {
                    setMissingAmountOnly(true);
                    setDataQualityOpen(false);
                  }}
                >
                  {dataQuality.missingAmount}
                </button>
              </li>
              <li className="flex justify-between py-2">
                <span>Missing close date</span>
                <button
                  type="button"
                  className="font-medium text-info"
                  onClick={() => {
                    setMissingCloseDateOnly(true);
                    setDataQualityOpen(false);
                  }}
                >
                  {dataQuality.missingCloseDate}
                </button>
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
                  Duplicate detection by name/amount is planned. Export CSV and
                  clean offline, or merge records from deal detail for now.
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