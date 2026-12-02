"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronDown,
  Columns3,
  Download,
  MoreHorizontal,
  Plus,
  X,
} from "lucide-react";
import { CrmToolbar, CrmViewTabs } from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  bulkCompanies,
  listCompanies,
  updateCompany,
  type CompanyItem,
} from "@/lib/api/crm";
import {
  enrollSequence,
  listSequences,
  listTargetAccounts,
  type SequenceListItem,
  type TargetAccount,
} from "@/lib/api/salesWorkspace";
import { listMembers } from "@/lib/api/rbac";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  companiesViewPath,
  companyDetailPath,
} from "@/lib/crm/companiesPaths";
import {
  TARGET_ACCOUNT_TABLE_COLUMNS,
  TARGET_ACCOUNT_VIEW_LABELS,
  TARGET_ACCOUNT_VIEWS,
  isTargetAccountView,
  layoutToTargetAccountViewType,
  targetAccountViewTypeToLayout,
  targetAccountsViewPath,
  type TargetAccountColumnId,
  type TargetAccountLayoutId,
  type TargetAccountViewId,
} from "@/lib/crm/targetAccountsPaths";

const COLUMNS_STORAGE_KEY = "bizvoice.target_accounts.columns.v1";

type CreateDateFilter = "any" | "7d" | "30d" | "90d";
type DealsFilter = "all" | "has" | "none";
type IcpFilter = "all" | "tier1" | "tier2" | "tier3" | "unset";

type Props = {
  view: TargetAccountViewId;
  layout: TargetAccountLayoutId;
};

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

function csvEscape(value: string): string {
  if (/[",\n]/.test(value)) return `"${value.replace(/"/g, '""')}"`;
  return value;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function defaultColumnState(): Record<TargetAccountColumnId, boolean> {
  return Object.fromEntries(
    TARGET_ACCOUNT_TABLE_COLUMNS.map((c) => [c.id, c.defaultOn]),
  ) as Record<TargetAccountColumnId, boolean>;
}

function loadColumnState(): Record<TargetAccountColumnId, boolean> {
  if (typeof window === "undefined") return defaultColumnState();
  try {
    const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return defaultColumnState();
    const parsed = JSON.parse(raw) as Partial<
      Record<TargetAccountColumnId, boolean>
    >;
    return { ...defaultColumnState(), ...parsed, company: true };
  } catch {
    return defaultColumnState();
  }
}

function companyToTarget(c: CompanyItem): TargetAccount {
  return {
    id: c.id,
    name: c.name,
    domain: c.domain ?? null,
    owner_user_id: c.owner_user_id ?? null,
    prospecting_recommended: Boolean(c.prospecting_recommended),
    target_account: Boolean(c.target_account),
    icp_tier: c.icp_tier ?? null,
    open_deals: 0,
    last_activity_at: c.updated_at ?? null,
    signals_json:
      (c.metadata?.signals as Record<string, unknown> | undefined) ?? null,
  };
}

export function TargetAccountsIndexClient({ view, layout }: Props) {
  const { ready, tenantId, user } = useAuth();
  const router = useRouter();
  const viewType = layoutToTargetAccountViewType(layout);

  const [allItems, setAllItems] = useState<TargetAccount[]>([]);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [ownerFilter, setOwnerFilter] = useState<"all" | "mine" | "unassigned">(
    "all",
  );
  const [icpFilter, setIcpFilter] = useState<IcpFilter>("all");
  const [dealsFilter, setDealsFilter] = useState<DealsFilter>("all");
  const [createDateFilter, setCreateDateFilter] =
    useState<CreateDateFilter>("any");
  const [owners, setOwners] = useState<{ user_id: string; label: string }[]>(
    [],
  );
  const [sequences, setSequences] = useState<SequenceListItem[]>([]);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [dataQualityOpen, setDataQualityOpen] = useState(false);
  const [rowMenuId, setRowMenuId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [enrollCompanyId, setEnrollCompanyId] = useState<string | null>(null);
  const [enrollSequenceId, setEnrollSequenceId] = useState("");
  const [enrollContactIds, setEnrollContactIds] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyBulk, setBusyBulk] = useState(false);
  const [columns, setColumns] =
    useState<Record<TargetAccountColumnId, boolean>>(defaultColumnState);

  useEffect(() => {
    setColumns(loadColumnState());
  }, []);

  const load = useCallback(async () => {
    try {
      let items: TargetAccount[] = [];
      try {
        const res = await listTargetAccounts();
        items = res.items ?? [];
      } catch {
        const cos = await listCompanies({ limit: 500, target_only: true });
        items = (cos.items ?? []).map(companyToTarget);
        if (!items.length) {
          const rec = await listCompanies({
            limit: 500,
            recommended_only: true,
          });
          items = (rec.items ?? []).map(companyToTarget);
        }
      }

      const [members, seqRes] = await Promise.all([
        tenantId
          ? listMembers(tenantId).catch(() => ({ items: [] }))
          : Promise.resolve({ items: [] }),
        listSequences().catch(() => ({ items: [] as SequenceListItem[] })),
      ]);

      setAllItems(items);
      setOwners(
        (members.items ?? []).map((m) => ({
          user_id: m.user_id,
          label: m.full_name || m.email,
        })),
      );
      setSequences(seqRes.items ?? []);
      setSelected(new Set());
      setError(null);
    } catch (err) {
      setAllItems([]);
      setError(errMessage(err, "Could not load target accounts"));
    }
  }, [tenantId]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const items = useMemo(() => {
    let next = allItems;
    if (view === "my" && user?.id) {
      next = next.filter((a) => a.owner_user_id === user.id);
    } else if (view === "recommended") {
      next = next.filter((a) => a.prospecting_recommended);
    }
    if (appliedSearch) {
      const q = appliedSearch.toLowerCase();
      next = next.filter(
        (a) =>
          a.name.toLowerCase().includes(q) ||
          (a.domain || "").toLowerCase().includes(q),
      );
    }
    if (ownerFilter === "mine" && user?.id) {
      next = next.filter((a) => a.owner_user_id === user.id);
    } else if (ownerFilter === "unassigned") {
      next = next.filter((a) => !a.owner_user_id);
    }
    if (icpFilter !== "all") {
      next = next.filter((a) => {
        const tier = (a.icp_tier || "").toLowerCase();
        if (icpFilter === "unset") return !tier;
        if (icpFilter === "tier1") return tier.includes("1");
        if (icpFilter === "tier2") return tier.includes("2");
        if (icpFilter === "tier3") return tier.includes("3");
        return true;
      });
    }
    if (dealsFilter === "has") {
      next = next.filter((a) => (a.open_deals ?? 0) > 0);
    } else if (dealsFilter === "none") {
      next = next.filter((a) => (a.open_deals ?? 0) === 0);
    }
    if (createDateFilter !== "any") {
      const days =
        createDateFilter === "7d" ? 7 : createDateFilter === "30d" ? 30 : 90;
      const cutoff = Date.now() - days * 24 * 60 * 60 * 1000;
      next = next.filter((a) => {
        const iso = a.last_activity_at;
        if (!iso) return false;
        const t = new Date(iso).getTime();
        return !Number.isNaN(t) && t >= cutoff;
      });
    }
    return next;
  }, [
    allItems,
    view,
    appliedSearch,
    ownerFilter,
    icpFilter,
    dealsFilter,
    createDateFilter,
    user?.id,
  ]);

  const dataQuality = useMemo(() => {
    const missingOwner = items.filter((a) => !a.owner_user_id).length;
    const missingIcp = items.filter((a) => !a.icp_tier).length;
    return { missingOwner, missingIcp };
  }, [items]);

  const visibleColumns = useMemo(
    () => TARGET_ACCOUNT_TABLE_COLUMNS.filter((c) => columns[c.id]),
    [columns],
  );

  const tabs = useMemo(
    () =>
      TARGET_ACCOUNT_VIEWS.map((id) => ({
        id,
        label: TARGET_ACCOUNT_VIEW_LABELS[id],
      })),
    [],
  );

  const filterCount =
    (view !== "all" ? 1 : 0) +
    (ownerFilter !== "all" ? 1 : 0) +
    (icpFilter !== "all" ? 1 : 0) +
    (dealsFilter !== "all" ? 1 : 0) +
    (createDateFilter !== "any" ? 1 : 0);

  function persistColumns(next: Record<TargetAccountColumnId, boolean>) {
    setColumns(next);
    try {
      window.localStorage.setItem(COLUMNS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  function navigate(
    nextView: TargetAccountViewId,
    nextLayout: TargetAccountLayoutId,
  ) {
    router.replace(targetAccountsViewPath(nextView, nextLayout));
  }

  function changeViewType(type: "table" | "board") {
    navigate(view, targetAccountViewTypeToLayout(type));
  }

  function ownerLabel(a: TargetAccount): string {
    if (!a.owner_user_id) return "No owner";
    if (user?.id && a.owner_user_id === user.id) return "You";
    const match = owners.find((o) => o.user_id === a.owner_user_id);
    return match?.label || "Assigned";
  }

  function signalsLabel(a: TargetAccount): string {
    if (!a.signals_json) return "—";
    return Object.keys(a.signals_json).slice(0, 3).join(", ") || "—";
  }

  function flagsLabel(a: TargetAccount): string {
    const parts: string[] = [];
    if (a.target_account) parts.push("Target");
    if (a.prospecting_recommended) parts.push("Recommended");
    return parts.length ? parts.join(" · ") : "—";
  }

  function cellValue(a: TargetAccount, col: TargetAccountColumnId): string {
    switch (col) {
      case "company":
        return a.name;
      case "owner":
        return ownerLabel(a);
      case "icp":
        return a.icp_tier || "—";
      case "open_deals":
        return String(a.open_deals ?? 0);
      case "signals":
        return signalsLabel(a);
      case "flags":
        return flagsLabel(a);
      case "last_activity":
        return formatWhen(a.last_activity_at);
      default:
        return "—";
    }
  }

  async function unmarkTarget(a: TargetAccount) {
    setRowMenuId(null);
    try {
      await updateCompany(a.id, { target_account: false });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    }
  }

  async function runBulkMark(mark: boolean) {
    if (!selected.size) return;
    setBusyBulk(true);
    try {
      await bulkCompanies({
        action: mark ? "mark_target" : "unmark_target",
        ids: Array.from(selected),
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk action failed"));
    } finally {
      setBusyBulk(false);
    }
  }

  function toggleSelect(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleSelectAll() {
    if (selected.size === items.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(items.map((a) => a.id)));
    }
  }

  function onExport() {
    const header = visibleColumns.map((c) => c.id);
    const lines = [
      header.join(","),
      ...items.map((a) =>
        visibleColumns
          .map((col) => csvEscape(cellValue(a, col.id)))
          .join(","),
      ),
    ];
    downloadBlob(
      new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" }),
      "target-accounts-export.csv",
    );
  }

  async function submitEnrollSequence() {
    if (!enrollSequenceId) {
      setError("Pick a sequence");
      return;
    }
    const ids = enrollContactIds
      .split(/[\s,;]+/)
      .map((x) => x.trim())
      .filter(Boolean);
    if (!ids.length) {
      setError("Enter at least one contact ID to enroll");
      return;
    }
    setBusy(true);
    try {
      const res = await enrollSequence(enrollSequenceId, {
        contact_ids: ids,
      });
      setEnrollCompanyId(null);
      setEnrollSequenceId("");
      setEnrollContactIds("");
      window.alert(
        `Enrolled ${res.enrolled} contact(s) for ${enrollCompanyId ? "company" : "sequence"}.`,
      );
    } catch (err) {
      setError(errMessage(err, "Enroll failed"));
    } finally {
      setBusy(false);
    }
  }

  const colSpan = 2 + visibleColumns.length;
  const emptyMessage =
    view !== "all" || filterCount > 0 || appliedSearch
      ? "No target accounts match the current filters."
      : "Identify and prioritize high-ROI accounts";

  return (
    <div className="pb-2">
      {error ? (
        <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <Panel className="flex min-h-[calc(100vh-7rem)] min-w-0 flex-1 flex-col overflow-hidden">
        <div className="flex flex-col gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="display text-[20px] font-medium tracking-tight text-text">
              Target accounts
            </h1>
            <p className="mt-0.5 text-xs text-text-muted">
              Prioritize high-ROI accounts with ICP tiers, signals, and
              prospecting flags.
            </p>
          </div>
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
                  <Link
                    href={companiesViewPath("all", "list", { surface: "sales" })}
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    See Companies
                  </Link>
                  <Link
                    href="/app/agent-hub"
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    Prospecting Agent
                  </Link>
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
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      setDataQualityOpen(true);
                    }}
                  >
                    Data quality
                  </button>
                </div>
              ) : null}
            </div>
            <div className="relative">
              <Button
                onClick={() => {
                  setAddMenuOpen((v) => !v);
                  setActionsOpen(false);
                }}
              >
                <Plus className="h-4 w-4" />
                Add target accounts
                <ChevronDown className="h-3.5 w-3.5 opacity-80" />
              </Button>
              {addMenuOpen ? (
                <div className="absolute right-0 z-30 mt-1 w-56 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
                  <Link
                    href={companiesViewPath("all", "list", { surface: "sales" })}
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setAddMenuOpen(false)}
                  >
                    Choose from Companies
                  </Link>
                  <p className="border-t border-line px-3 py-2 text-[11px] text-text-soft">
                    Tip: bulk-select companies and use Mark target, or open row
                    ⋯ on the Sales Companies index.
                  </p>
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
              if (isTargetAccountView(id)) navigate(id, layout);
            }}
            onAdd={() =>
              window.alert(
                "Custom target account views are coming soon.",
              )
            }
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
              </>
            }
            quickFilters={
              <>
                {view !== "all" ? (
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 text-sm text-text"
                    onClick={() => navigate("all", layout)}
                  >
                    {TARGET_ACCOUNT_VIEW_LABELS[view]} (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
                  </button>
                ) : null}
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={ownerFilter}
                  onChange={(e) =>
                    setOwnerFilter(e.target.value as typeof ownerFilter)
                  }
                >
                  <option value="all">Owner: all</option>
                  <option value="mine">My accounts</option>
                  <option value="unassigned">Unassigned</option>
                </select>
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={icpFilter}
                  onChange={(e) =>
                    setIcpFilter(e.target.value as IcpFilter)
                  }
                >
                  <option value="all">ICP tier: all</option>
                  <option value="tier1">Tier 1</option>
                  <option value="tier2">Tier 2</option>
                  <option value="tier3">Tier 3</option>
                  <option value="unset">Not set</option>
                </select>
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={dealsFilter}
                  onChange={(e) =>
                    setDealsFilter(e.target.value as DealsFilter)
                  }
                >
                  <option value="all">Open deals: any</option>
                  <option value="has">Has open deals</option>
                  <option value="none">No open deals</option>
                </select>
                <select
                  className="h-9 rounded-full border border-line-strong bg-white px-3 text-sm text-text-muted"
                  value={createDateFilter}
                  onChange={(e) =>
                    setCreateDateFilter(e.target.value as CreateDateFilter)
                  }
                >
                  <option value="any">Activity date: any</option>
                  <option value="7d">Active last 7 days</option>
                  <option value="30d">Active last 30 days</option>
                  <option value="90d">Active last 90 days</option>
                </select>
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
                {TARGET_ACCOUNT_TABLE_COLUMNS.map((col) => (
                  <label
                    key={col.id}
                    className="inline-flex items-center gap-2 text-sm text-text"
                  >
                    <input
                      type="checkbox"
                      className="rounded-[4px]"
                      checked={columns[col.id]}
                      disabled={col.id === "company"}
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

          {dataQualityOpen ? (
            <div className="rounded-[8px] border border-line bg-white p-4">
              <div className="mb-2 flex items-center justify-between">
                <p className="text-sm font-semibold text-text">Data quality</p>
                <button
                  type="button"
                  className="text-xs text-text-muted hover:text-text"
                  onClick={() => setDataQualityOpen(false)}
                >
                  Close
                </button>
              </div>
              <ul className="space-y-1 text-sm text-text-muted">
                <li>
                  Missing owner:{" "}
                  <strong className="text-text">{dataQuality.missingOwner}</strong>
                </li>
                <li>
                  Missing ICP tier:{" "}
                  <strong className="text-text">{dataQuality.missingIcp}</strong>
                </li>
              </ul>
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
                onClick={() => void runBulkMark(true)}
              >
                Mark target
              </Button>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                disabled={busyBulk}
                onClick={() => void runBulkMark(false)}
              >
                Unmark target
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

        <div className="min-h-0 flex-1 overflow-auto border-t border-line">
          {!items.length ? (
            <div className="px-6 py-16 text-center">
              <h3 className="text-base font-semibold text-text">{emptyMessage}</h3>
              <ul className="mx-auto mt-4 max-w-lg space-y-2 text-left text-sm text-text-muted">
                <li>Align sales on a single view of account engagement.</li>
                <li>Mark companies as targets from Sales Companies.</li>
                <li>Route recommended accounts to Prospecting Agent.</li>
              </ul>
              <Link href={companiesViewPath("all", "list", { surface: "sales" })}>
                <Button className="mt-6">Choose companies</Button>
              </Link>
            </div>
          ) : (
            <table className="min-w-full text-left text-sm">
              <thead className="sticky top-0 z-10 border-b border-line bg-bg-muted text-xs uppercase tracking-wide text-text-soft">
                <tr>
                  <th className="w-10 px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label="Select all"
                      checked={
                        items.length > 0 && selected.size === items.length
                      }
                      onChange={() => toggleSelectAll()}
                    />
                  </th>
                  {visibleColumns.map((col) => (
                    <th key={col.id} className="px-3 py-2">
                      {col.label}
                    </th>
                  ))}
                  <th className="w-12 px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((a) => (
                  <tr key={a.id} className="hover:bg-bg-muted/60">
                    <td className="px-3 py-2">
                      <input
                        type="checkbox"
                        checked={selected.has(a.id)}
                        onChange={() => toggleSelect(a.id)}
                        aria-label={`Select ${a.name}`}
                      />
                    </td>
                    {visibleColumns.map((col) => (
                      <td key={col.id} className="px-3 py-2">
                        {col.id === "company" ? (
                          <div>
                            <Link
                              href={companyDetailPath(a.id)}
                              className="font-medium text-text hover:text-info"
                            >
                              {a.name}
                            </Link>
                            <p className="text-xs text-text-soft">
                              {a.domain || "—"}
                            </p>
                          </div>
                        ) : (
                          <span className="text-text-muted">
                            {cellValue(a, col.id)}
                          </span>
                        )}
                      </td>
                    ))}
                    <td className="relative px-3 py-2">
                      <button
                        type="button"
                        className="rounded-[6px] px-2 py-1 text-xs text-text-muted hover:bg-bg-muted"
                        onClick={() =>
                          setRowMenuId((id) => (id === a.id ? null : a.id))
                        }
                      >
                        ⋯
                      </button>
                      {rowMenuId === a.id ? (
                        <div className="absolute right-2 z-20 mt-1 w-52 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
                          <Link
                            href={companyDetailPath(a.id)}
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Open company
                          </Link>
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                            onClick={() => void unmarkTarget(a)}
                          >
                            Unmark target
                          </button>
                          <Link
                            href={`/app/agent-hub?company=${encodeURIComponent(a.id)}`}
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Add to Prospecting Agent
                          </Link>
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                            onClick={() => {
                              setRowMenuId(null);
                              setEnrollCompanyId(a.id);
                            }}
                          >
                            Enroll sequence
                          </button>
                          <Link
                            href="/app/sales/queue"
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            Add to queue
                          </Link>
                          <Link
                            href="/app/agent-hub"
                            className="block px-3 py-2 text-sm hover:bg-bg-muted"
                            onClick={() => setRowMenuId(null)}
                          >
                            See Agent Hub
                          </Link>
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td
                    colSpan={colSpan}
                    className="px-3 py-2 text-xs text-text-soft"
                  >
                    {items.length} account{items.length === 1 ? "" : "s"}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
        </div>
      </Panel>

      {enrollCompanyId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-[10px] border border-line bg-white p-5 shadow-[var(--shadow-md)]">
            <h3 className="text-sm font-semibold text-text">Enroll sequence</h3>
            <p className="mt-1 text-xs text-text-muted">
              Pick a sequence and paste contact IDs for this target account.
            </p>
            <select
              className="mt-3 h-9 w-full rounded-[8px] border border-line px-3 text-sm"
              value={enrollSequenceId}
              onChange={(e) => setEnrollSequenceId(e.target.value)}
            >
              <option value="">Select sequence…</option>
              {sequences.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <textarea
              className="mt-3 min-h-[80px] w-full rounded-[8px] border border-line px-3 py-2 text-sm"
              value={enrollContactIds}
              onChange={(e) => setEnrollContactIds(e.target.value)}
              placeholder="Contact IDs…"
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  setEnrollCompanyId(null);
                  setEnrollSequenceId("");
                  setEnrollContactIds("");
                }}
              >
                Cancel
              </Button>
              <Button disabled={busy} onClick={() => void submitEnrollSequence()}>
                Enroll
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}