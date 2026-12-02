"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ChevronDown,
  Download,
  ExternalLink,
  MoreHorizontal,
  Plus,
  Trash2,
} from "lucide-react";
import {
  ConnectEmailBanner,
  CreateContactDrawer,
  CrmBoard,
  CrmToolbar,
  CrmViewTabs,
  ImportContactsDrawer,
  SlideOver,
  type ContactFormValues,
  type CrmBoardColumn,
} from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  bulkContacts,
  createContact,
  deleteContact,
  exportContactsCsv,
  listCompanies,
  listContacts,
  updateContact,
  type CompanyItem,
  type ContactItem,
} from "@/lib/api/crm";
import {
  createCrmView,
  deleteCrmView,
  getContactFormDef,
  listCrmViews,
  saveContactFormDef,
  updateCrmView,
  type CrmFormField,
  type CrmViewItem,
} from "@/lib/api/crmViews";
import { useAuth } from "@/lib/auth/AuthProvider";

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
  if (s === "mql") return "marketing_qualified_lead";
  if (s === "sql") return "sales_qualified_lead";
  if (LIFECYCLE_COLUMNS.some((c) => c.id === s)) return s;
  return "other";
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).slice(0, 2);
  return parts.map((p) => p[0]?.toUpperCase() ?? "").join("") || "?";
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return "—";
  }
}

const VIEW_STORAGE_KEY = "bizvoice.contacts.viewType";

function ContactsPageInner() {
  const { ready, tenantId, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [items, setItems] = useState<ContactItem[]>([]);
  const [total, setTotal] = useState(0);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [q, setQ] = useState("");
  const [lifecycleFilter, setLifecycleFilter] = useState<string>("all");
  const [viewType, setViewType] = useState<"table" | "board">("table");
  const [viewTab, setViewTab] = useState("all");
  const [savedViews, setSavedViews] = useState<CrmViewItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [createLifecycle, setCreateLifecycle] = useState<string | undefined>();
  const [importOpen, setImportOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [formBuilderOpen, setFormBuilderOpen] = useState(false);
  const [formFields, setFormFields] = useState<CrmFormField[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyBulk, setBusyBulk] = useState(false);
  const [sortBy, setSortBy] = useState<"updated" | "created" | "name">("updated");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [newViewName, setNewViewName] = useState("");
  const [bulkLifecycle, setBulkLifecycle] = useState("lead");

  useEffect(() => {
    try {
      const stored = localStorage.getItem(VIEW_STORAGE_KEY);
      if (stored === "board" || stored === "table") setViewType(stored);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    if (searchParams.get("create") === "1") setCreateOpen(true);
    if (searchParams.get("views") === "1") setSettingsOpen(true);
    const layout = searchParams.get("layout");
    if (layout === "board" || layout === "table") setViewType(layout);
    const view = searchParams.get("view");
    if (view === "my" || view === "unassigned" || view === "all") {
      setViewTab(view);
    } else if (view) {
      setViewTab(`view:${view}`);
    }
  }, [searchParams]);

  const load = useCallback(async () => {
    try {
      const ownerFilter =
        viewTab === "my" && user?.id
          ? { owner_user_id: user.id }
          : viewTab === "unassigned"
            ? { unassigned: true as const }
            : {};
      const [contacts, cos, views, formDef] = await Promise.all([
        listContacts({
          q: q || undefined,
          lifecycle_status:
            lifecycleFilter !== "all" ? lifecycleFilter : undefined,
          sort: sortBy,
          sort_dir: sortBy === "name" ? "asc" : sortDir,
          limit: 500,
          ...ownerFilter,
        }),
        listCompanies(),
        listCrmViews("contact").catch(() => ({ items: [] as CrmViewItem[] })),
        getContactFormDef().catch(() => ({ fields: [] as CrmFormField[] })),
      ]);
      setItems(contacts.items ?? []);
      setTotal(contacts.total ?? contacts.items?.length ?? 0);
      setCompanies(cos.items ?? []);
      setSavedViews(views.items ?? []);
      if (formDef.fields?.length) setFormFields(formDef.fields);
      setSelected(new Set());
      setError(null);
    } catch (err) {
      setItems([]);
      setTotal(0);
      setError(errMessage(err, "Failed to load contacts"));
    }
  }, [q, lifecycleFilter, sortBy, sortDir, viewTab, user?.id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const companyName = useCallback(
    (id: string | null) => companies.find((c) => c.id === id)?.name,
    [companies],
  );

  const tabs = useMemo(() => {
    const base = [
      { id: "all", label: "All contacts" },
      { id: "my", label: "My contacts" },
      { id: "unassigned", label: "Unassigned contacts" },
    ];
    for (const v of savedViews) {
      base.push({ id: `view:${v.id}`, label: v.name });
    }
    return base;
  }, [savedViews]);

  const filtered = useMemo(() => {
    if (viewTab.startsWith("view:")) {
      const view = savedViews.find((v) => `view:${v.id}` === viewTab);
      const lf = (view?.filters as { lifecycle_status?: string | null } | null)
        ?.lifecycle_status;
      if (lf) {
        return items.filter(
          (c) => normalizeLifecycle(c.lifecycle_status) === normalizeLifecycle(lf),
        );
      }
    }
    return items;
  }, [items, viewTab, savedViews]);

  const boardColumns: CrmBoardColumn<ContactItem>[] = useMemo(() => {
    return LIFECYCLE_COLUMNS.map((col) => ({
      id: col.id,
      label: col.label,
      tone: col.tone,
      items: filtered.filter(
        (c) => normalizeLifecycle(c.lifecycle_status) === col.id,
      ),
    }));
  }, [filtered]);

  function changeViewType(type: "table" | "board") {
    setViewType(type);
    try {
      localStorage.setItem(VIEW_STORAGE_KEY, type);
    } catch {
      /* ignore */
    }
  }

  function openCreate(lifecycle?: string) {
    setCreateLifecycle(lifecycle);
    setCreateOpen(true);
    setAddMenuOpen(false);
  }

  async function onCreate(
    values: ContactFormValues,
    opts?: { addAnother?: boolean },
  ) {
    setBusy(true);
    try {
      await createContact({
        full_name: values.full_name || null,
        first_name: values.first_name || null,
        last_name: values.last_name || null,
        phone_e164: values.phone_e164 || null,
        email: values.email || null,
        company_id: values.company_id || null,
        lifecycle_status: values.lifecycle_status || "lead",
        lead_status: values.lead_status || null,
        job_title: values.job_title || null,
        notes: values.notes || null,
      });
      if (!opts?.addAnother) {
        setCreateOpen(false);
        setCreateLifecycle(undefined);
        router.replace("/app/contacts");
      }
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
      await updateContact(id, { lifecycle_status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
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
    if (selected.size === filtered.length) setSelected(new Set());
    else setSelected(new Set(filtered.map((c) => c.id)));
  }

  async function runBulk(action: "delete" | "change_lifecycle" | "assign") {
    if (!selected.size) return;
    setBusyBulk(true);
    try {
      await bulkContacts({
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

  async function onExport() {
    try {
      const blob = await exportContactsCsv({
        q: q || undefined,
        lifecycle_status:
          lifecycleFilter !== "all" ? lifecycleFilter : undefined,
        owner_user_id:
          viewTab === "my" && user?.id ? user.id : undefined,
        unassigned: viewTab === "unassigned" || undefined,
      });
      downloadBlob(blob, "contacts-export.csv");
    } catch (err) {
      setError(errMessage(err, "Export failed"));
    }
  }

  function ownerLabel(c: ContactItem): string {
    if (!c.owner_user_id) return "No owner";
    if (user?.id && c.owner_user_id === user.id) return "You";
    return "Assigned";
  }

  return (
    <div className="pb-2">
      {error ? (
        <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex flex-col gap-4 xl:flex-row xl:items-start">
        <ConnectEmailBanner
          surface="contacts"
          className="xl:sticky xl:top-4 xl:w-[340px] xl:shrink-0"
        />
      <Panel className="flex min-h-[calc(100vh-7rem)] min-w-0 flex-1 flex-col overflow-hidden">
        <div className="flex flex-col gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="display text-[20px] font-medium tracking-tight text-text">
            Contacts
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
                }}
              >
                <MoreHorizontal className="h-4 w-4" />
              </button>
              {actionsOpen ? (
                <div className="absolute right-0 z-20 mt-1 w-52 overflow-hidden rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow-md)]">
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => {
                      setActionsOpen(false);
                      setFormBuilderOpen(true);
                    }}
                  >
                    Edit properties
                  </button>
                  <Link
                    href="/app/contacts/restore"
                    className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    onClick={() => setActionsOpen(false)}
                  >
                    Restore contacts
                  </Link>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm text-text-soft"
                    disabled
                    title="Coming soon"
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
                }}
              >
                <Plus className="h-4 w-4" />
                Add contacts
                <ChevronDown className="h-3.5 w-3.5 opacity-80" />
              </Button>
              {addMenuOpen ? (
                <div className="absolute right-0 z-20 mt-1 w-44 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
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
            activeId={viewTab}
            onChange={(id) => {
              setViewTab(id);
              const qs = new URLSearchParams(searchParams.toString());
              if (id === "all") qs.delete("view");
              else if (id.startsWith("view:")) qs.set("view", id.slice(5));
              else qs.set("view", id);
              router.replace(
                `/app/contacts${qs.toString() ? `?${qs}` : ""}`,
              );
            }}
            onAdd={() => router.push("/app/contacts?views=1")}
          />
        </div>
        <div className="space-y-3 px-5 py-3">
          <CrmToolbar
            search={q}
            onSearchChange={setQ}
            onSearchSubmit={() => void load()}
            viewType={viewType}
            onViewTypeChange={changeViewType}
            onOpenSort={() => {
              if (sortBy === "updated") {
                setSortBy("name");
                setSortDir("asc");
              } else if (sortBy === "name") {
                setSortBy("created");
                setSortDir("desc");
              } else {
                setSortBy("updated");
                setSortDir("desc");
              }
            }}
            onOpenSettings={() => setSettingsOpen(true)}
            quickFilters={
              <>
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
                <span className="text-xs text-text-soft">
                  Sort: {sortBy}
                  {sortBy === "name" ? " A–Z" : " newest"}
                </span>
              </>
            }
          />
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
                        filtered.length > 0 && selected.size === filtered.length
                      }
                      onChange={toggleSelectAll}
                    />
                  </th>
                  <th className="px-4 py-3 font-normal">Name</th>
                  <th className="px-4 py-3 font-normal">Email</th>
                  <th className="px-4 py-3 font-normal">Phone number</th>
                  <th className="px-4 py-3 font-normal">Contact owner</th>
                  <th className="px-4 py-3 font-normal">Primary company</th>
                  <th className="px-4 py-3 font-normal">Lead status</th>
                  <th className="px-4 py-3 font-normal">Create date</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody>
                {filtered.map((c) => (
                  <tr
                    key={c.id}
                    className="border-t border-line hover:bg-bg-muted"
                  >
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        className="rounded-[4px]"
                        checked={selected.has(c.id)}
                        onChange={() => toggleSelect(c.id)}
                      />
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        href={`/app/contacts/${c.id}`}
                        className="inline-flex items-center gap-2 font-normal text-info hover:underline"
                      >
                        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-bg-muted text-[10px] font-semibold text-text-muted">
                          {initials(c.full_name || c.email || "?")}
                        </span>
                        {c.full_name || "—"}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {c.email ? (
                        <span className="inline-flex items-center gap-1">
                          {c.email}
                          <ExternalLink className="h-3 w-3 opacity-50" />
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {c.phone_e164 || "—"}
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {ownerLabel(c)}
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {companyName(c.company_id) || c.company || "—"}
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {(c.lead_status || "—").replace(/_/g, " ")}
                    </td>
                    <td className="px-4 py-3 text-text-muted">
                      {formatWhen(c.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        className="text-text-soft hover:text-alert"
                        onClick={() =>
                          void deleteContact(c.id)
                            .then(load)
                            .catch((err) =>
                              setError(errMessage(err, "Delete failed")),
                            )
                        }
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
                {!filtered.length ? (
                  <tr>
                    <td
                      colSpan={9}
                      className="px-4 py-10 text-center text-text-soft"
                    >
                      No contacts yet.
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
                    href={`/app/contacts/${c.id}`}
                    className="font-semibold text-text hover:underline"
                    onClick={(e) => e.stopPropagation()}
                    draggable={false}
                  >
                    {c.full_name || c.email || "Untitled"}
                  </Link>
                  <p className="mt-1 truncate text-xs text-text-muted">
                    {c.email || c.phone_e164 || "—"}
                  </p>
                  <p className="mt-0.5 truncate text-xs text-text-soft">
                    {companyName(c.company_id) || c.company || ownerLabel(c)}
                  </p>
                </div>
              )}
              renderColumnFooter={(col) => (
                <button
                  type="button"
                  className="w-full rounded-[6px] px-2 py-1.5 text-left text-xs font-medium text-info hover:bg-bg-muted"
                  onClick={() => openCreate(col.id)}
                >
                  + Contact
                </button>
              )}
            />
          </div>
        )}

        <div className="mt-auto flex items-center justify-between gap-3 border-t border-line px-4 py-2.5">
          <span className="inline-flex rounded-full bg-bg-muted px-3 py-1 text-xs text-text-muted">
            {total || filtered.length} contacts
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

      <CreateContactDrawer
        open={createOpen}
        onClose={() => {
          setCreateOpen(false);
          setCreateLifecycle(undefined);
          router.replace("/app/contacts");
        }}
        onSubmit={onCreate}
        companies={companies}
        busy={busy}
        defaultLifecycle={createLifecycle}
        fields={
          formFields.length
            ? formFields.map((f) => ({
                key: f.key as keyof ContactFormValues,
                label: f.label,
                type: f.type,
              }))
            : undefined
        }
        onEditForm={() => {
          setCreateOpen(false);
          setFormBuilderOpen(true);
        }}
      />

      <ImportContactsDrawer
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={() => void load()}
        onError={setError}
      />

      <SlideOver
        open={settingsOpen}
        title="View settings"
        onClose={() => {
          setSettingsOpen(false);
          router.replace("/app/contacts");
        }}
      >
        <label className="mb-4 block text-sm font-medium">
          Active view
          <input
            className="mt-1.5 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
            defaultValue={
              tabs.find((t) => t.id === viewTab)?.label || "All contacts"
            }
            readOnly
          />
        </label>
        <p className="mb-2 text-sm font-medium text-text">View type</p>
        <div className="mb-4 flex gap-2">
          <Button
            variant={viewType === "table" ? "primary" : "secondary"}
            onClick={() => changeViewType("table")}
          >
            Table
          </Button>
          <Button
            variant={viewType === "board" ? "primary" : "secondary"}
            onClick={() => changeViewType("board")}
          >
            Board
          </Button>
        </div>

        <p className="mb-2 text-sm font-medium text-text">Save as new view</p>
        <div className="mb-4 flex gap-2">
          <input
            className="h-9 flex-1 rounded-[6px] border border-line px-3 text-sm"
            placeholder="View name"
            value={newViewName}
            onChange={(e) => setNewViewName(e.target.value)}
          />
          <Button
            disabled={!newViewName.trim() || busy}
            onClick={async () => {
              setBusy(true);
              try {
                const created = await createCrmView({
                  object_type: "contact",
                  name: newViewName.trim(),
                  view_type: viewType,
                  filters: {
                    lifecycle_status:
                      lifecycleFilter !== "all" ? lifecycleFilter : null,
                    q: q || null,
                    owner:
                      viewTab === "my"
                        ? "me"
                        : viewTab === "unassigned"
                          ? "none"
                          : null,
                  },
                  sort: { by: sortBy },
                  sharing: "private",
                });
                setNewViewName("");
                setViewTab(`view:${created.id}`);
                await load();
              } catch (err) {
                setError(errMessage(err, "Could not save view"));
              } finally {
                setBusy(false);
              }
            }}
          >
            Save
          </Button>
        </div>

        {viewTab.startsWith("view:") ? (
          <div className="mb-4 space-y-2 rounded-[6px] border border-line p-3">
            <p className="text-xs text-text-soft">This saved view</p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                onClick={async () => {
                  const id = viewTab.slice(5);
                  try {
                    await updateCrmView(id, { sharing: "tenant" });
                    await load();
                  } catch (err) {
                    setError(errMessage(err, "Share failed"));
                  }
                }}
              >
                Share with team
              </Button>
              <Button
                variant="secondary"
                className="h-8 px-2.5 text-xs"
                onClick={() => {
                  const url = `${window.location.origin}/app/contacts?view=${viewTab.slice(5)}`;
                  void navigator.clipboard?.writeText(url);
                }}
              >
                Copy link
              </Button>
              <Button
                variant="ghost"
                className="h-8 px-2.5 text-xs text-alert"
                onClick={async () => {
                  const id = viewTab.slice(5);
                  if (!confirm("Delete this view?")) return;
                  try {
                    await deleteCrmView(id);
                    setViewTab("all");
                    await load();
                  } catch (err) {
                    setError(errMessage(err, "Delete view failed"));
                  }
                }}
              >
                Delete
              </Button>
            </div>
          </div>
        ) : null}

        <p className="text-xs text-text-muted">
          Saved views persist per tenant. Form builder is available from Create
          Contact → Edit this form.
        </p>
      </SlideOver>

      <SlideOver
        open={formBuilderOpen}
        title="Edit Contact form"
        widthClass="max-w-lg"
        onClose={() => setFormBuilderOpen(false)}
        footer={
          <Button
            onClick={async () => {
              try {
                const fields =
                  formFields.length > 0
                    ? formFields
                    : [
                        { key: "email", label: "Email", type: "email" as const },
                        {
                          key: "first_name",
                          label: "First name",
                          type: "text" as const,
                        },
                        {
                          key: "last_name",
                          label: "Last name",
                          type: "text" as const,
                        },
                        {
                          key: "phone_e164",
                          label: "Phone number",
                          type: "text" as const,
                        },
                        {
                          key: "lifecycle_status",
                          label: "Lifecycle stage",
                          type: "select" as const,
                        },
                        {
                          key: "lead_status",
                          label: "Lead status",
                          type: "select" as const,
                        },
                      ];
                await saveContactFormDef(fields);
                setFormFields(fields);
                setFormBuilderOpen(false);
                setCreateOpen(true);
              } catch (err) {
                setError(errMessage(err, "Save form failed"));
              }
            }}
          >
            Save and close
          </Button>
        }
      >
        <p className="mb-4 text-sm text-text-muted">
          Drag order is saved top-to-bottom. Email or name should remain
          available.
        </p>
        <div className="space-y-2">
          {(formFields.length
            ? formFields
            : [
                { key: "email", label: "Email", type: "email" as const },
                {
                  key: "first_name",
                  label: "First name",
                  type: "text" as const,
                },
                { key: "last_name", label: "Last name", type: "text" as const },
                {
                  key: "phone_e164",
                  label: "Phone number",
                  type: "text" as const,
                },
                {
                  key: "lifecycle_status",
                  label: "Lifecycle stage",
                  type: "select" as const,
                },
                {
                  key: "lead_status",
                  label: "Lead status",
                  type: "select" as const,
                },
              ]
          ).map((f, idx, arr) => (
            <div
              key={`${f.key}-${idx}`}
              className="flex items-center gap-2 rounded-[6px] border border-line bg-white px-3 py-2"
            >
              <span className="text-xs text-text-soft">⋮⋮</span>
              <span className="flex-1 text-sm font-semibold">{f.label}</span>
              <button
                type="button"
                className="text-xs font-semibold text-text-muted"
                disabled={idx === 0}
                onClick={() => {
                  const next = [...(formFields.length ? formFields : arr)];
                  const tmp = next[idx - 1];
                  next[idx - 1] = next[idx];
                  next[idx] = tmp;
                  setFormFields(next);
                }}
              >
                Up
              </button>
              <button
                type="button"
                className="text-xs font-semibold text-text-muted"
                disabled={idx >= arr.length - 1}
                onClick={() => {
                  const next = [...(formFields.length ? formFields : arr)];
                  const tmp = next[idx + 1];
                  next[idx + 1] = next[idx];
                  next[idx] = tmp;
                  setFormFields(next);
                }}
              >
                Down
              </button>
            </div>
          ))}
        </div>
      </SlideOver>
      </div>
    </div>
  );
}

export default function ContactsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading contacts…</p>
      }
    >
      <ContactsPageInner />
    </Suspense>
  );
}
