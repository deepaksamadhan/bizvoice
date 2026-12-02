"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  Circle,
  Download,
  MoreHorizontal,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  Workflow,
} from "lucide-react";
import {
  CreateTaskDrawer,
  CrmBoard,
  CrmToolbar,
  CrmViewTabs,
  EMPTY_TASK_DRAFT,
  EMPTY_TASK_FILTERS,
  ImportTasksDrawer,
  TaskAdvancedFilters,
  TaskFilterBar,
  TaskSortPopover,
  TASK_SORT_OPTIONS,
  countActiveTaskFilters,
  duePresetIso,
  taskToDraft,
  type CrmBoardColumn,
  type TaskDraft,
  type TaskFilterState,
} from "@/components/crm";
import { Button, IconButton, Panel } from "@/components/ui";
import { SlideOver } from "@/components/crm/SlideOver";
import { ApiError } from "@/lib/api/client";
import {
  TASK_BOARD_STATUSES,
  bulkTasks,
  deleteTask,
  listTasks,
  listTaskQueues,
  listTenantMembers,
  updateTask,
  type CrmTaskItem,
  type TaskPriority,
  type TaskQueueItem,
  type TaskSortKey,
  type TaskStatus,
  type TaskType,
  type TaskView,
  type TenantMember,
} from "@/lib/api/crm";
import {
  createCrmView,
  deleteCrmView,
  listCrmViews,
  updateCrmView,
  type CrmViewItem,
} from "@/lib/api/crmViews";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  TASK_VIEW_LABELS,
  TASK_VIEWS,
  isTaskView,
  layoutToTaskViewType,
  taskDetailPath,
  taskViewTypeToLayout,
  tasksViewPath,
  type TaskLayoutId,
  type TasksSurface,
  type TaskViewId,
} from "@/lib/crm/tasksPaths";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const PRESET_TABS: { id: TaskViewId; label: string }[] = TASK_VIEWS.map(
  (id) => ({ id, label: TASK_VIEW_LABELS[id] }),
);

const VIEW_STORAGE_KEY = "bizvoice.tasks.viewType";
const HEADER_COLLAPSE_KEY = "bizvoice.tasks.collapseHeader";
const COLUMNS_KEY = "bizvoice.tasks.columns";
const SETTINGS_KEY = "bizvoice.tasks.settings";
const PAGE_SIZE = 50;

const ALL_COLUMNS = [
  { id: "title", label: "Task Title" },
  { id: "stage", label: "Task stage" },
  { id: "type", label: "Task type" },
  { id: "due", label: "Due date" },
  { id: "contacts", label: "Contacts" },
  { id: "companies", label: "Companies" },
  { id: "deals", label: "Deals" },
  { id: "assignee", label: "Assigned to" },
  { id: "priority", label: "Priority" },
  { id: "queue", label: "Queue" },
] as const;

type ColumnId = (typeof ALL_COLUMNS)[number]["id"];

function formatDue(iso: string | null | undefined): string {
  if (!iso) return "No due date";
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: "numeric",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return "—";
  }
}

function typeLabel(t: TaskType | string): string {
  if (t === "call") return "Call";
  if (t === "email") return "Email";
  return "To-do";
}

function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function assocList(task: CrmTaskItem, type: string) {
  return (task.associations || []).filter((a) => a.object_type === type);
}

type Props = {
  view: TaskViewId;
  layout: TaskLayoutId;
  surface?: TasksSurface;
};

function salesQueueSearch(
  viewTab: string,
  filters: TaskFilterState,
): string {
  const params = new URLSearchParams();
  params.set("source", "tasks");
  if (viewTab === "due_today") params.set("due", "today");
  else if (viewTab === "overdue") params.set("due", "overdue");
  if (filters.type !== "all") params.set("task_type", filters.type);
  const s = params.toString();
  return s ? `?${s}` : "";
}

function salesQueueTaskHref(task: CrmTaskItem): string {
  const params = new URLSearchParams();
  params.set("source", "tasks");
  if (task.task_type) params.set("task_type", task.task_type);
  return `/app/sales/queue?${params.toString()}`;
}

export function TasksIndexClient({
  view,
  layout,
  surface = "crm",
}: Props) {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const searchRef = useRef<HTMLInputElement>(null);
  const viewType = layoutToTaskViewType(layout);
  const indexPath = tasksViewPath(view, layout, { surface });

  const [items, setItems] = useState<CrmTaskItem[]>([]);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [queues, setQueues] = useState<TaskQueueItem[]>([]);
  const [savedViews, setSavedViews] = useState<CrmViewItem[]>([]);
  const [q, setQ] = useState("");
  const [qDebounced, setQDebounced] = useState("");
  const [viewTab, setViewTab] = useState<string>(view);
  const [filters, setFilters] = useState<TaskFilterState>(EMPTY_TASK_FILTERS);
  const [moreFiltersOpen, setMoreFiltersOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [sortBy, setSortBy] = useState<TaskSortKey>("due_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [sortOpen, setSortOpen] = useState(false);
  const [moreViewsOpen, setMoreViewsOpen] = useState(false);
  const [viewsManagerOpen, setViewsManagerOpen] = useState(false);
  const [viewsSearch, setViewsSearch] = useState("");
  const [savedSnapshot, setSavedSnapshot] = useState<{
    filters: TaskFilterState;
    sortBy: TaskSortKey;
    sortDir: "asc" | "desc";
    columns: ColumnId[];
    q: string;
  } | null>(null);
  const [columns, setColumns] = useState<ColumnId[]>([
    "title",
    "stage",
    "type",
    "due",
    "contacts",
    "companies",
    "deals",
    "assignee",
  ]);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [headerCollapsed, setHeaderCollapsed] = useState(false);
  const [compactRows, setCompactRows] = useState(false);
  const [offset, setOffset] = useState(0);
  const [expandedAssoc, setExpandedAssoc] = useState<Set<string>>(new Set());
  const [refreshing, setRefreshing] = useState(false);
  const [refreshedAt, setRefreshedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [actionsOpen, setActionsOpen] = useState(false);
  const [editing, setEditing] = useState<CrmTaskItem | null>(null);
  const [draft, setDraft] = useState<TaskDraft>(EMPTY_TASK_DRAFT);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const replacePath = useCallback(
    (
      nextView: TaskViewId,
      nextLayout: TaskLayoutId,
      opts?: { create?: boolean },
    ) => {
      router.replace(tasksViewPath(nextView, nextLayout, { surface, ...opts }));
    },
    [router, surface],
  );

  useEffect(() => {
    setViewTab(view);
  }, [view]);

  useEffect(() => {
    try {
      if (localStorage.getItem(HEADER_COLLAPSE_KEY) === "1")
        setHeaderCollapsed(true);
      const cols = localStorage.getItem(COLUMNS_KEY);
      if (cols) {
        const parsed = JSON.parse(cols) as ColumnId[];
        if (Array.isArray(parsed) && parsed.length) setColumns(parsed);
      }
      const settings = localStorage.getItem(SETTINGS_KEY);
      if (settings) {
        const parsed = JSON.parse(settings) as { compactRows?: boolean };
        if (parsed.compactRows) setCompactRows(true);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => setQDebounced(q), 300);
    return () => window.clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "/" && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (searchParams.get("create") === "1") {
      setEditing(null);
      setDraft({
        ...EMPTY_TASK_DRAFT,
        due_at: toLocalInput(duePresetIso("business3")),
      });
      setDrawerOpen(true);
    }
  }, [searchParams]);

  const changeViewType = (type: "table" | "board") => {
    const nextLayout = taskViewTypeToLayout(type);
    try {
      localStorage.setItem(VIEW_STORAGE_KEY, type);
    } catch {
      /* ignore */
    }
    const pathView: TaskViewId = isTaskView(viewTab) ? viewTab : view;
    const create = searchParams.get("create") === "1";
    replacePath(pathView, nextLayout, create ? { create: true } : undefined);
  };

  const applyViewFilters = useCallback((view: CrmViewItem) => {
    const f = (view.filters || {}) as Record<string, unknown>;
    const next: TaskFilterState = {
      ...EMPTY_TASK_FILTERS,
      assignee: String(f.assignee ?? "all"),
      type: String(f.type ?? "all"),
      stage: String(f.stage ?? "all"),
      queue: String(f.queue ?? "all"),
      due: (f.due as TaskFilterState["due"]) || "any",
      priority: String(f.priority ?? "all"),
      associatedType: String(f.associatedType ?? ""),
      associatedId: String(f.associatedId ?? ""),
      associatedLabel: String(f.associatedLabel ?? ""),
    };
    setFilters(next);
    setQ(String(f.q ?? ""));
    const s = (view.sort || {}) as Record<string, unknown>;
    if (s.by) setSortBy(s.by as TaskSortKey);
    if (s.dir === "asc" || s.dir === "desc") setSortDir(s.dir);
    if (Array.isArray(view.columns) && view.columns.length) {
      setColumns(view.columns as ColumnId[]);
    }
    setSavedSnapshot({
      filters: next,
      sortBy: (s.by as TaskSortKey) || "due_at",
      sortDir: s.dir === "desc" ? "desc" : "asc",
      columns: (view.columns as ColumnId[]) || columns,
      q: String(f.q ?? ""),
    });
  }, [columns]);

  const changeViewTab = (id: string) => {
    setViewTab(id);
    setOffset(0);
    if (isTaskView(id)) {
      const create = searchParams.get("create") === "1";
      replacePath(id, layout, create ? { create: true } : undefined);
    }
    const saved = savedViews.find((v) => v.id === id);
    if (saved) applyViewFilters(saved);
  };

  const load = useCallback(async () => {
    try {
      const preset: TaskView = isTaskView(viewTab) ? viewTab : "all";
      const [tasksRes, membersRes, queuesRes, viewsRes] = await Promise.all([
        listTasks({
          view: preset,
          q: qDebounced.trim() || undefined,
          assignee_user_id:
            filters.assignee !== "all" ? filters.assignee : undefined,
          task_type:
            filters.type !== "all" ? (filters.type as TaskType) : undefined,
          status:
            filters.stage !== "all"
              ? (filters.stage as TaskStatus)
              : undefined,
          queue_id: filters.queue !== "all" ? filters.queue : undefined,
          priority:
            filters.priority !== "all"
              ? (filters.priority as TaskPriority)
              : undefined,
          due_preset: filters.due !== "any" ? filters.due : undefined,
          associated_type: filters.associatedType || undefined,
          associated_id: filters.associatedId || undefined,
          sort: sortBy,
          sort_dir: sortDir,
          limit: PAGE_SIZE,
          offset,
        }),
        tenantId
          ? listTenantMembers(tenantId).catch(() => ({
              items: [] as TenantMember[],
            }))
          : Promise.resolve({ items: [] as TenantMember[] }),
        listTaskQueues({ limit: 200 }).catch(() => ({
          items: [] as TaskQueueItem[],
        })),
        listCrmViews("task").catch(() => ({ items: [] as CrmViewItem[] })),
      ]);
      setItems(tasksRes.items ?? []);
      setMembers(membersRes.items ?? []);
      setQueues(queuesRes.items ?? []);
      setSavedViews(viewsRes.items ?? []);
      setRefreshedAt(new Date());
      setError(null);
      setSelected(new Set());
    } catch (err) {
      setItems([]);
      const msg = errMessage(err, "Failed to load tasks");
      setError(
        msg === "Failed to fetch"
          ? "Couldn’t reach the API. Check that the backend is running, then retry."
          : msg,
      );
    }
  }, [
    viewTab,
    qDebounced,
    filters,
    sortBy,
    sortDir,
    offset,
    tenantId,
  ]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onRefresh() {
    setRefreshing(true);
    try {
      await load();
    } finally {
      setRefreshing(false);
    }
  }

  const activeFilterCount = countActiveTaskFilters(filters) + (qDebounced.trim() ? 1 : 0);
  const hasAdvanced = Boolean(filters.associatedType && filters.associatedId);

  const tabs = useMemo(
    () => [
      ...PRESET_TABS,
      ...savedViews
        .filter((v) => v.sharing !== "hidden")
        .slice(0, 6)
        .map((v) => ({ id: v.id, label: v.name })),
    ],
    [savedViews],
  );

  const boardColumns: CrmBoardColumn<CrmTaskItem>[] = useMemo(
    () =>
      TASK_BOARD_STATUSES.map((col) => ({
        id: col.id,
        label: col.label,
        tone: col.tone,
        items: items.filter((t) => {
          const status = t.status === "open" ? "not_started" : t.status;
          return status === col.id;
        }),
      })),
    [items],
  );

  function openCreate(status?: Exclude<TaskStatus, "open">) {
    setEditing(null);
    setDraft({
      ...EMPTY_TASK_DRAFT,
      status: status || "not_started",
      due_at: toLocalInput(duePresetIso("business3")),
    });
    setDrawerOpen(true);
    const pathView: TaskViewId = isTaskView(viewTab) ? viewTab : view;
    replacePath(pathView, layout, { create: true });
  }

  function openEdit(task: CrmTaskItem) {
    setEditing(task);
    setDraft(taskToDraft(task));
    setDrawerOpen(true);
  }

  async function moveStatus(taskId: string, status: TaskStatus) {
    try {
      await updateTask(taskId, { status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Status update failed"));
    }
  }

  async function toggleComplete(task: CrmTaskItem) {
    const next =
      task.status === "completed" ? "not_started" : ("completed" as const);
    await moveStatus(task.id, next);
  }

  async function onDelete(taskId: string) {
    if (!window.confirm("Delete this task?")) return;
    try {
      await deleteTask(taskId);
      if (editing?.id === taskId) {
        setDrawerOpen(false);
        setEditing(null);
      }
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    }
  }

  async function runBulk(
    action: "complete" | "change_stage" | "change_queue" | "assign" | "delete",
    extra?: { status?: TaskStatus; queue_id?: string; assignee_user_id?: string },
  ) {
    if (!selected.size) return;
    try {
      await bulkTasks({
        task_ids: Array.from(selected),
        action,
        ...extra,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk action failed"));
    }
  }

  function currentViewPayload() {
    return {
      object_type: "task" as const,
      view_type: viewType,
      filters: {
        assignee: filters.assignee,
        type: filters.type,
        stage: filters.stage,
        queue: filters.queue,
        due: filters.due,
        priority: filters.priority,
        associatedType: filters.associatedType,
        associatedId: filters.associatedId,
        associatedLabel: filters.associatedLabel,
        q,
      },
      sort: { by: sortBy, dir: sortDir },
      columns,
    };
  }

  async function onAddView() {
    const name = window.prompt("Name for this saved view?");
    if (!name?.trim()) return;
    try {
      const created = await createCrmView({
        ...currentViewPayload(),
        name: name.trim(),
      });
      setSavedViews((prev) => [...prev, created]);
      setSavedSnapshot({
        filters: { ...filters },
        sortBy,
        sortDir,
        columns: [...columns],
        q,
      });
      changeViewTab(created.id);
    } catch (err) {
      setError(errMessage(err, "Could not save view"));
    }
  }

  async function onCloneView() {
    const name = window.prompt("Clone view as…", `Copy of ${viewTab}`);
    if (!name?.trim()) return;
    try {
      const created = await createCrmView({
        ...currentViewPayload(),
        name: name.trim(),
      });
      setSavedViews((prev) => [...prev, created]);
      changeViewTab(created.id);
    } catch (err) {
      setError(errMessage(err, "Could not clone view"));
    }
  }

  function resetToLastSaved() {
    if (!savedSnapshot) {
      setFilters(EMPTY_TASK_FILTERS);
      setQ("");
      return;
    }
    setFilters(savedSnapshot.filters);
    setSortBy(savedSnapshot.sortBy);
    setSortDir(savedSnapshot.sortDir);
    setColumns(savedSnapshot.columns);
    setQ(savedSnapshot.q);
    setOffset(0);
  }

  function exportCsv() {
    const rowsSource = selected.size
      ? items.filter((t) => selected.has(t.id))
      : items;
    const header = [
      "title",
      "status",
      "task_type",
      "due_at",
      "contacts",
      "companies",
      "deals",
      "assignee",
      "queue",
      "priority",
    ];
    const rows = rowsSource.map((t) =>
      [
        t.title,
        t.status,
        t.task_type,
        t.due_at || "",
        assocList(t, "contact")
          .map((a) => a.label || a.object_id)
          .join("; "),
        assocList(t, "company")
          .map((a) => a.label || a.object_id)
          .join("; "),
        assocList(t, "deal")
          .map((a) => a.label || a.object_id)
          .join("; "),
        t.assignee_name || "",
        t.queue_name || "",
        t.priority,
      ]
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(","),
    );
    const blob = new Blob([[header.join(","), ...rows].join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tasks-${viewTab}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function persistColumns(next: ColumnId[]) {
    setColumns(next);
    try {
      localStorage.setItem(COLUMNS_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  const refreshedLabel = refreshedAt
    ? `Refreshed ${Math.max(
        0,
        Math.round((Date.now() - refreshedAt.getTime()) / 1000),
      )}s ago`
    : null;

  const sortLabel =
    TASK_SORT_OPTIONS.find((o) => o.id === sortBy)?.label || sortBy;

  const filteredSavedViews = savedViews.filter((v) =>
    v.name.toLowerCase().includes(viewsSearch.trim().toLowerCase()),
  );

  const cellPad = compactRows ? "px-3 py-1.5" : "px-4 py-3";

  useEffect(() => {
    if (!actionsOpen && !addMenuOpen && !moreViewsOpen) return;
    const onDoc = () => {
      setActionsOpen(false);
      setAddMenuOpen(false);
      setMoreViewsOpen(false);
    };
    const t = window.setTimeout(() => document.addEventListener("click", onDoc), 0);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener("click", onDoc);
    };
  }, [actionsOpen, addMenuOpen, moreViewsOpen]);

  return (
    <div className="pb-2">
      {error ? (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-orange-soft bg-orange-soft px-4 py-3">
          <p className="text-sm text-orange">{error}</p>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              className="h-8 text-xs"
              onClick={() => void onRefresh()}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </Button>
            <button
              type="button"
              className="text-sm text-orange underline-offset-2 hover:underline"
              onClick={() => setError(null)}
            >
              Dismiss
            </button>
          </div>
        </div>
      ) : null}

      <Panel className="flex min-h-[calc(100vh-7rem)] flex-col overflow-hidden">
        {!headerCollapsed ? (
          <div className="flex flex-col gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h1 className="display text-[20px] font-medium tracking-tight text-text">
                Tasks
              </h1>
              <p className="mt-0.5 text-sm text-text-muted">
                Track follow-ups across contacts, deals, and queues.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {surface === "sales" ? (
                <Link
                  href={`/app/sales/queue${salesQueueSearch(viewTab, filters)}`}
                  className="inline-flex h-9 items-center rounded-[8px] bg-primary px-3 text-sm font-semibold text-white hover:opacity-95"
                >
                  Start All
                </Link>
              ) : null}
              <div className="relative" onClick={(e) => e.stopPropagation()}>
                <IconButton
                  aria-label="Actions"
                  onClick={() => {
                    setActionsOpen((o) => !o);
                    setAddMenuOpen(false);
                  }}
                >
                  <MoreHorizontal className="h-4 w-4" />
                </IconButton>
                {actionsOpen ? (
                  <div className="absolute right-0 z-20 mt-1 w-52 overflow-hidden rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow-md)]">
                    <Link
                      href="/app/tasks/queues"
                      className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    >
                      Manage queues
                    </Link>
                    <Link
                      href="/app/tasks/restore"
                      className="block px-3 py-2 text-sm hover:bg-bg-muted"
                    >
                      Restore tasks
                    </Link>
                  </div>
                ) : null}
              </div>
              <div className="relative" onClick={(e) => e.stopPropagation()}>
                <Button
                  onClick={() => {
                    setAddMenuOpen((o) => !o);
                    setActionsOpen(false);
                  }}
                >
                  <Plus className="h-4 w-4" />
                  Add tasks
                  <ChevronDown className="h-3.5 w-3.5 opacity-70" />
                </Button>
                {addMenuOpen ? (
                  <div className="absolute right-0 z-20 mt-1 w-48 overflow-hidden rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow-md)]">
                    <button
                      type="button"
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                      onClick={() => {
                        setAddMenuOpen(false);
                        openCreate();
                      }}
                    >
                      Create task
                    </button>
                    <button
                      type="button"
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                      onClick={() => {
                        setAddMenuOpen(false);
                        setImportOpen(true);
                      }}
                    >
                      Import CSV
                    </button>
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        <div className="px-3">
          <CrmViewTabs
            tabs={tabs}
            activeId={viewTab}
            onChange={changeViewTab}
            onAdd={() => void onAddView()}
            trailing={
              <div className="relative shrink-0" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  className="rounded-[6px] px-3 py-2.5 text-sm text-text-muted hover:text-text"
                  onClick={() => setMoreViewsOpen((o) => !o)}
                >
                  More
                </button>
                {moreViewsOpen ? (
                  <div className="absolute right-0 z-30 mt-1 w-72 rounded-[8px] border border-line bg-white p-2 shadow-[var(--shadow-md)]">
                    <input
                      className="mb-2 h-8 w-full rounded-[6px] border border-line px-2 text-sm"
                      placeholder="Search pinned views"
                      value={viewsSearch}
                      onChange={(e) => setViewsSearch(e.target.value)}
                    />
                    {filteredSavedViews.map((v) => (
                      <button
                        key={v.id}
                        type="button"
                        className="block w-full rounded-[6px] px-2 py-1.5 text-left text-sm hover:bg-bg-muted"
                        onClick={() => {
                          setMoreViewsOpen(false);
                          changeViewTab(v.id);
                        }}
                      >
                        {v.name}
                      </button>
                    ))}
                    <button
                      type="button"
                      className="mt-1 block w-full border-t border-line px-2 pt-2 text-left text-sm text-primary hover:underline"
                      onClick={() => {
                        setMoreViewsOpen(false);
                        setViewsManagerOpen(true);
                      }}
                    >
                      All views
                    </button>
                  </div>
                ) : null}
              </div>
            }
          />
        </div>

        <div className="relative space-y-3 px-5 py-3">
          <CrmToolbar
            search={q}
            onSearchChange={(v) => {
              setQ(v);
              setOffset(0);
            }}
            searchInputRef={searchRef}
            viewType={viewType}
            onViewTypeChange={changeViewType}
            filterCount={activeFilterCount}
            filtersPressed={moreFiltersOpen || advancedOpen}
            onOpenFilters={() => setMoreFiltersOpen((o) => !o)}
            onOpenSort={() => setSortOpen((o) => !o)}
            sortLabel={sortLabel}
            onOpenSettings={() => setSettingsOpen(true)}
            onCollapseHeader={() => {
              const next = !headerCollapsed;
              setHeaderCollapsed(next);
              try {
                localStorage.setItem(HEADER_COLLAPSE_KEY, next ? "1" : "0");
              } catch {
                /* ignore */
              }
            }}
            quickFilters={
              <>
                <TaskFilterBar
                  filters={filters}
                  onChange={(next) => {
                    setFilters(next);
                    setOffset(0);
                  }}
                  members={members}
                  queues={queues}
                  moreOpen={moreFiltersOpen}
                  onMoreOpenChange={setMoreFiltersOpen}
                  onOpenAdvanced={() => setAdvancedOpen(true)}
                  onClearAdvanced={() =>
                    setFilters((f) => ({
                      ...f,
                      priority: "all",
                      associatedType: "",
                      associatedId: "",
                      associatedLabel: "",
                    }))
                  }
                  hasAdvanced={hasAdvanced || filters.priority !== "all"}
                />
                <Link
                  href="/app/workflows?template=create-task"
                  className="inline-flex h-8 items-center gap-1 rounded-full border border-line-strong px-3 text-sm text-text-muted hover:border-line"
                >
                  <Workflow className="h-3.5 w-3.5" />
                  Automate
                </Link>
                {viewType === "table" ? (
                  <button
                    type="button"
                    className="text-sm text-primary hover:underline"
                    onClick={() => setColumnsOpen(true)}
                  >
                    Edit columns
                  </button>
                ) : null}
              </>
            }
          />
          <div className="absolute top-12 right-5">
            <TaskSortPopover
              open={sortOpen}
              onClose={() => setSortOpen(false)}
              sortBy={sortBy}
              sortDir={sortDir}
              onChange={(by, dir) => {
                setSortBy(by);
                setSortDir(dir);
                setOffset(0);
              }}
            />
          </div>

          {selected.size > 0 ? (
            <div className="flex flex-wrap items-center gap-2 rounded-[8px] border border-line bg-surface px-3 py-2 text-sm">
              <span>{selected.size} selected</span>
              <Button
                variant="secondary"
                className="h-8 text-xs"
                onClick={() => void runBulk("complete")}
              >
                Complete
              </Button>
              <Button
                variant="secondary"
                className="h-8 text-xs"
                onClick={exportCsv}
              >
                Export selected
              </Button>
              <Button
                variant="secondary"
                className="h-8 text-xs text-alert"
                onClick={() => {
                  if (window.confirm(`Delete ${selected.size} tasks?`)) {
                    void runBulk("delete");
                  }
                }}
              >
                Delete
              </Button>
            </div>
          ) : null}
        </div>

        {viewType === "table" ? (
          <div className="min-h-0 flex-1 overflow-x-auto border-t border-line">
            {items.length === 0 ? (
              <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
                <p className="text-sm font-medium text-text">
                  No Tasks match the current filters.
                </p>
                <p className="mt-1 max-w-md text-sm text-text-soft">
                  Expecting to see new Tasks? Try again in a few seconds as the
                  system catches up.
                </p>
                <div className="mt-4 flex gap-2">
                  {activeFilterCount > 0 ? (
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setFilters(EMPTY_TASK_FILTERS);
                        setQ("");
                      }}
                    >
                      Clear filters
                    </Button>
                  ) : null}
                  <Button onClick={() => openCreate()}>
                    <Plus className="h-4 w-4" />
                    Create task
                  </Button>
                </div>
              </div>
            ) : (
              <table className="w-full min-w-[1100px] text-left text-sm">
                <thead>
                  <tr className="text-sm font-normal text-text-muted">
                    <th className={`${cellPad} w-10`}>
                      <input
                        type="checkbox"
                        checked={
                          items.length > 0 && selected.size === items.length
                        }
                        onChange={() => {
                          if (selected.size === items.length)
                            setSelected(new Set());
                          else setSelected(new Set(items.map((t) => t.id)));
                        }}
                        aria-label="Select all"
                      />
                    </th>
                    <th className={`${cellPad} w-10`} />
                    {columns.map((colId) => (
                      <th key={colId} className={`${cellPad} font-normal`}>
                        {ALL_COLUMNS.find((c) => c.id === colId)?.label}
                      </th>
                    ))}
                    <th className={cellPad} />
                  </tr>
                </thead>
                <tbody>
                  {items.map((t) => (
                    <tr
                      key={t.id}
                      className="border-t border-line hover:bg-bg-muted"
                    >
                      <td className={cellPad}>
                        <input
                          type="checkbox"
                          checked={selected.has(t.id)}
                          onChange={() => {
                            setSelected((prev) => {
                              const next = new Set(prev);
                              if (next.has(t.id)) next.delete(t.id);
                              else next.add(t.id);
                              return next;
                            });
                          }}
                          aria-label={`Select ${t.title}`}
                        />
                      </td>
                      <td className={cellPad}>
                        <button
                          type="button"
                          onClick={() => void toggleComplete(t)}
                          className="text-text-soft hover:text-primary"
                        >
                          {t.status === "completed" ? (
                            <CheckCircle2 className="h-4 w-4 text-green" />
                          ) : (
                            <Circle className="h-4 w-4" />
                          )}
                        </button>
                      </td>
                      {columns.map((colId) => {
                        if (colId === "title")
                          return (
                            <td key={colId} className={cellPad}>
                              <Link
                                href={taskDetailPath(t.id, surface)}
                                className="font-medium text-info hover:underline"
                              >
                                {t.title}
                              </Link>
                            </td>
                          );
                        if (colId === "stage")
                          return (
                            <td key={colId} className={cellPad}>
                              <select
                                className="rounded-[6px] border border-line bg-white px-2 py-1 text-sm"
                                value={
                                  t.status === "open" ? "not_started" : t.status
                                }
                                onChange={(e) =>
                                  void moveStatus(
                                    t.id,
                                    e.target.value as TaskStatus,
                                  )
                                }
                              >
                                {TASK_BOARD_STATUSES.map((col) => (
                                  <option key={col.id} value={col.id}>
                                    {col.label}
                                  </option>
                                ))}
                              </select>
                            </td>
                          );
                        if (colId === "type")
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} text-text-muted`}
                            >
                              {typeLabel(t.task_type)}
                            </td>
                          );
                        if (colId === "due")
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} ${t.overdue ? "text-alert" : "text-text-muted"}`}
                            >
                              <span className="inline-flex items-center gap-1">
                                {t.overdue ? (
                                  <AlertTriangle className="h-3.5 w-3.5" />
                                ) : (
                                  <CalendarDays className="h-3.5 w-3.5" />
                                )}
                                {formatDue(t.due_at)}
                              </span>
                            </td>
                          );
                        if (
                          colId === "contacts" ||
                          colId === "companies" ||
                          colId === "deals"
                        ) {
                          const ot =
                            colId === "contacts"
                              ? "contact"
                              : colId === "companies"
                                ? "company"
                                : "deal";
                          const list = assocList(t, ot);
                          const key = `${t.id}:${ot}`;
                          const expanded = expandedAssoc.has(key);
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} text-text-muted`}
                            >
                              {list.length === 0 ? (
                                "—"
                              ) : (
                                <div>
                                  <button
                                    type="button"
                                    className="text-left text-info hover:underline"
                                    onClick={() =>
                                      setExpandedAssoc((prev) => {
                                        const next = new Set(prev);
                                        if (next.has(key)) next.delete(key);
                                        else next.add(key);
                                        return next;
                                      })
                                    }
                                  >
                                    {list[0]?.label || list[0]?.object_id}
                                    {list.length > 1
                                      ? ` +${list.length - 1}`
                                      : ""}
                                  </button>
                                  {expanded ? (
                                    <ul className="mt-1 space-y-0.5 text-xs">
                                      {list.map((a) => (
                                        <li key={a.object_id}>
                                          {ot === "contact" ? (
                                            <Link
                                              href={`/app/contacts/${a.object_id}`}
                                              className="text-info hover:underline"
                                            >
                                              {a.label || a.object_id}
                                            </Link>
                                          ) : (
                                            a.label || a.object_id
                                          )}
                                        </li>
                                      ))}
                                    </ul>
                                  ) : null}
                                </div>
                              )}
                            </td>
                          );
                        }
                        if (colId === "assignee")
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} text-text-muted`}
                            >
                              {t.assignee_name || "—"}
                            </td>
                          );
                        if (colId === "priority")
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} capitalize text-text-muted`}
                            >
                              {t.priority}
                            </td>
                          );
                        if (colId === "queue")
                          return (
                            <td
                              key={colId}
                              className={`${cellPad} text-text-muted`}
                            >
                              {t.queue_name || "—"}
                            </td>
                          );
                        return <td key={colId} className={cellPad} />;
                      })}
                      <td className={`${cellPad} text-right`}>
                        <div className="flex items-center justify-end gap-2">
                          {surface === "sales" ? (
                            <Link
                              href={salesQueueTaskHref(t)}
                              className="text-xs text-primary hover:underline"
                            >
                              Start in queue
                            </Link>
                          ) : null}
                          <button
                            type="button"
                            className="text-text-soft hover:text-alert"
                            onClick={() => void onDelete(t.id)}
                            aria-label="Delete task"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ) : (
          <div className="min-h-0 flex-1 border-t border-line px-3 pt-3">
            <CrmBoard
              columns={boardColumns}
              getKey={(t) => t.id}
              emptyLabel="No tasks"
              onMove={(id, toColumnId) =>
                void moveStatus(id, toColumnId as TaskStatus)
              }
              renderColumnFooter={(col) =>
                col.id === "completed" || col.id === "deferred" ? null : (
                  <button
                    type="button"
                    className="w-full rounded-[6px] px-2 py-1.5 text-left text-xs font-medium text-primary hover:bg-white"
                    onClick={() =>
                      openCreate(col.id as Exclude<TaskStatus, "open">)
                    }
                  >
                    + Task
                  </button>
                )
              }
              renderCard={(t) => (
                <div>
                  <div className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={selected.has(t.id)}
                      onChange={(e) => {
                        e.stopPropagation();
                        setSelected((prev) => {
                          const next = new Set(prev);
                          if (next.has(t.id)) next.delete(t.id);
                          else next.add(t.id);
                          return next;
                        });
                      }}
                      onClick={(e) => e.stopPropagation()}
                    />
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void toggleComplete(t);
                      }}
                      className="mt-0.5 shrink-0 text-text-soft hover:text-primary"
                    >
                      {t.status === "completed" ? (
                        <CheckCircle2 className="h-4 w-4 text-green" />
                      ) : (
                        <Circle className="h-4 w-4" />
                      )}
                    </button>
                    <Link
                      href={taskDetailPath(t.id, surface)}
                      className="min-w-0 flex-1 text-left text-sm font-medium text-info hover:underline"
                      onClick={(e) => e.stopPropagation()}
                      draggable={false}
                    >
                      {t.title}
                    </Link>
                    <span
                      className={`mt-1 h-2 w-2 shrink-0 rounded-full ${
                        t.priority === "high"
                          ? "bg-alert"
                          : t.priority === "low"
                            ? "bg-text-soft"
                            : "bg-orange"
                      }`}
                      title={t.priority}
                    />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-text-muted">
                    <span className="rounded-[4px] bg-bg-muted px-1.5 py-0.5">
                      {typeLabel(t.task_type)}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 ${t.overdue ? "text-alert" : ""}`}
                    >
                      {t.overdue ? (
                        <AlertTriangle className="h-3 w-3" />
                      ) : (
                        <CalendarDays className="h-3 w-3" />
                      )}
                      {formatDue(t.due_at)}
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {(t.associations || []).slice(0, 3).map((a) => (
                      <span
                        key={`${a.object_type}:${a.object_id}`}
                        className="rounded-full bg-bg-muted px-1.5 py-0.5 text-[10px] text-text-soft"
                      >
                        {a.label || a.object_type}
                      </span>
                    ))}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="text-xs text-text-soft hover:text-primary"
                      onClick={(e) => {
                        e.stopPropagation();
                        openEdit(t);
                      }}
                    >
                      Edit
                    </button>
                    {surface === "sales" ? (
                      <Link
                        href={salesQueueTaskHref(t)}
                        className="text-xs text-primary hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        Start in queue
                      </Link>
                    ) : null}
                  </div>
                </div>
              )}
            />
          </div>
        )}

        <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-2.5">
          <div className="flex items-center gap-3">
            <span className="inline-flex rounded-full bg-bg-muted px-3 py-1 text-xs text-text-muted">
              {items.length} tasks
            </span>
            {refreshedLabel ? (
              <span className="hidden text-xs text-text-soft sm:inline">
                {refreshedLabel}
              </span>
            ) : null}
            <div className="flex items-center gap-1 text-xs">
              <Button
                variant="ghost"
                className="h-7 px-2 text-xs"
                disabled={offset === 0}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
              >
                Prev
              </Button>
              <Button
                variant="ghost"
                className="h-7 px-2 text-xs"
                disabled={items.length < PAGE_SIZE}
                onClick={() => setOffset((o) => o + PAGE_SIZE)}
              >
                Next
              </Button>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <IconButton
              aria-label="Refresh"
              disabled={refreshing}
              onClick={() => void onRefresh()}
              className="h-8 w-8 rounded-[6px]"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
              />
            </IconButton>
            <Button
              variant="secondary"
              className="h-8 px-3 text-xs"
              onClick={exportCsv}
            >
              <Download className="h-3.5 w-3.5" />
              Export
            </Button>
            <IconButton
              aria-label="Reset to last saved view"
              title="Reset to last view's save"
              onClick={resetToLastSaved}
              className="h-8 w-8 rounded-[6px]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </IconButton>
            <IconButton
              aria-label="Clone to new view"
              title="Clone to new view"
              className="h-8 w-8 rounded-[6px]"
              onClick={() => void onCloneView()}
            >
              <Plus className="h-3.5 w-3.5" />
            </IconButton>
          </div>
        </div>
      </Panel>

      <CreateTaskDrawer
        open={drawerOpen}
        editing={editing}
        draft={draft}
        onDraftChange={setDraft}
        tenantId={tenantId}
        onClose={() => {
          setDrawerOpen(false);
          setEditing(null);
          router.replace(indexPath);
        }}
        onError={() => {}}
        onSaved={({ addAnother }) => {
          if (editing || !addAnother) {
            setDrawerOpen(false);
            setEditing(null);
            setDraft(EMPTY_TASK_DRAFT);
            router.replace(indexPath);
          } else {
            setDraft((d) => ({
              ...EMPTY_TASK_DRAFT,
              status: d.status,
              task_type: d.task_type,
              priority: d.priority,
              assignee_user_id: d.assignee_user_id,
              queue_id: d.queue_id,
              due_at: toLocalInput(duePresetIso("business3")),
            }));
          }
          void load();
        }}
      />

      <ImportTasksDrawer
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onError={(msg) => setError(msg)}
        onImported={() => void load()}
      />

      <TaskAdvancedFilters
        open={advancedOpen}
        onClose={() => setAdvancedOpen(false)}
        filters={filters}
        onApply={(next) => {
          setFilters(next);
          setOffset(0);
        }}
      />

      <SlideOver
        open={columnsOpen}
        title="Edit columns"
        onClose={() => setColumnsOpen(false)}
        footer={
          <Button onClick={() => setColumnsOpen(false)}>Done</Button>
        }
      >
        <ul className="space-y-2">
          {ALL_COLUMNS.map((col) => (
            <li key={col.id}>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={columns.includes(col.id)}
                  disabled={col.id === "title"}
                  onChange={(e) => {
                    if (e.target.checked)
                      persistColumns([...columns, col.id]);
                    else
                      persistColumns(columns.filter((c) => c !== col.id));
                  }}
                />
                {col.label}
              </label>
            </li>
          ))}
        </ul>
      </SlideOver>

      <SlideOver
        open={settingsOpen}
        title="View settings"
        onClose={() => setSettingsOpen(false)}
        footer={
          <Button onClick={() => setSettingsOpen(false)}>Done</Button>
        }
      >
        <div className="space-y-4 text-sm">
          <label className="flex items-center justify-between gap-3">
            <span>Default layout</span>
            <select
              className="h-9 rounded-[6px] border border-line px-2"
              value={viewType}
              onChange={(e) =>
                changeViewType(e.target.value as "table" | "board")
              }
            >
              <option value="board">Board</option>
              <option value="table">Table</option>
            </select>
          </label>
          <label className="flex items-center justify-between gap-3">
            <span>Compact rows</span>
            <input
              type="checkbox"
              checked={compactRows}
              onChange={(e) => {
                setCompactRows(e.target.checked);
                try {
                  localStorage.setItem(
                    SETTINGS_KEY,
                    JSON.stringify({ compactRows: e.target.checked }),
                  );
                } catch {
                  /* ignore */
                }
              }}
            />
          </label>
          <p className="text-xs text-text-soft">
            Quick filters follow HubSpot: Assigned to + More (type, stage, due,
            queue). Priority and associations live under Advanced filters.
          </p>
        </div>
      </SlideOver>

      <SlideOver
        open={viewsManagerOpen}
        title="All views"
        onClose={() => setViewsManagerOpen(false)}
      >
        <ul className="space-y-2">
          {savedViews.length === 0 ? (
            <li className="text-sm text-text-soft">No saved views yet.</li>
          ) : (
            savedViews.map((v) => (
              <li
                key={v.id}
                className="flex items-center justify-between gap-2 rounded-[6px] border border-line px-3 py-2 text-sm"
              >
                <button
                  type="button"
                  className="text-left font-medium text-info hover:underline"
                  onClick={() => {
                    setViewsManagerOpen(false);
                    changeViewTab(v.id);
                  }}
                >
                  {v.name}
                </button>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="text-xs text-text-muted hover:underline"
                    onClick={async () => {
                      const name = window.prompt("Rename view", v.name);
                      if (!name?.trim()) return;
                      try {
                        const updated = await updateCrmView(v.id, {
                          name: name.trim(),
                        });
                        setSavedViews((prev) =>
                          prev.map((x) => (x.id === v.id ? updated : x)),
                        );
                      } catch (err) {
                        setError(errMessage(err, "Rename failed"));
                      }
                    }}
                  >
                    Rename
                  </button>
                  <button
                    type="button"
                    className="text-xs text-alert hover:underline"
                    onClick={async () => {
                      if (!window.confirm(`Delete view “${v.name}”?`)) return;
                      try {
                        await deleteCrmView(v.id);
                        setSavedViews((prev) =>
                          prev.filter((x) => x.id !== v.id),
                        );
                        if (viewTab === v.id) changeViewTab("all");
                      } catch (err) {
                        setError(errMessage(err, "Delete failed"));
                      }
                    }}
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))
          )}
        </ul>
      </SlideOver>
    </div>
  );
}
