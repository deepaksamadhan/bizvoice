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
import { CrmBoard, CrmToolbar, CrmViewTabs, type CrmBoardColumn } from "@/components/crm";
import { Button, Panel } from "@/components/ui";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createSequence,
  enrollSequence,
  getSequence,
  listSequences,
  type SequenceListItem,
  type SequenceStep,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";
import {
  SEQUENCE_BOARD_COLUMNS,
  SEQUENCE_TABLE_COLUMNS,
  SEQUENCE_VIEW_LABELS,
  SEQUENCE_VIEWS,
  isSequenceView,
  layoutToSequenceViewType,
  sequenceEditorPath,
  sequenceViewTypeToLayout,
  sequencesViewPath,
  type SequenceColumnId,
  type SequenceLayoutId,
  type SequenceViewId,
} from "@/lib/crm/sequencesPaths";

const COLUMNS_STORAGE_KEY = "bizvoice.sequences.columns.v1";

type StatusFilter = "all" | "active" | "draft" | "paused";

type Props = {
  view: SequenceViewId;
  layout: SequenceLayoutId;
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

function stepsCount(s: SequenceListItem): number {
  return s.steps_count ?? s.steps?.length ?? 0;
}

function normalizeBoardStatus(status: string | undefined): string {
  const s = (status || "draft").toLowerCase();
  if (s === "active") return "active";
  if (s === "draft") return "draft";
  return "paused";
}

function statusTone(
  status: string,
): "success" | "info" | "warn" | "violet" | "muted" {
  const s = status.toLowerCase();
  if (s === "active") return "success";
  if (s === "draft") return "info";
  if (s === "paused") return "warn";
  return "muted";
}

const TEMPLATE_OUTBOUND: SequenceStep[] = [
  {
    position: 0,
    step_type: "automated_email",
    delay_business_days: 0,
    title: "Intro email",
    body: "Hi {{first_name}},\n\nI wanted to reach out about…",
    pause_until_complete: false,
  },
  {
    position: 1,
    step_type: "call",
    delay_business_days: 2,
    title: "Follow-up call",
    body: null,
    pause_until_complete: true,
  },
];

const TEMPLATE_NURTURE: SequenceStep[] = [
  {
    position: 0,
    step_type: "automated_email",
    delay_business_days: 0,
    title: "Value email 1",
    body: "Hi {{first_name}}, sharing a quick insight…",
    pause_until_complete: false,
  },
  {
    position: 1,
    step_type: "manual_email",
    delay_business_days: 3,
    title: "Manual check-in",
    body: null,
    pause_until_complete: true,
  },
  {
    position: 2,
    step_type: "call",
    delay_business_days: 5,
    title: "Nurture call",
    body: null,
    pause_until_complete: true,
  },
];

function defaultColumnState(): Record<SequenceColumnId, boolean> {
  return Object.fromEntries(
    SEQUENCE_TABLE_COLUMNS.map((c) => [c.id, c.defaultOn]),
  ) as Record<SequenceColumnId, boolean>;
}

function loadColumnState(): Record<SequenceColumnId, boolean> {
  if (typeof window === "undefined") return defaultColumnState();
  try {
    const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return defaultColumnState();
    const parsed = JSON.parse(raw) as Partial<Record<SequenceColumnId, boolean>>;
    return { ...defaultColumnState(), ...parsed, name: true };
  } catch {
    return defaultColumnState();
  }
}

export function SequencesIndexClient({ view, layout }: Props) {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const viewType = layoutToSequenceViewType(layout);

  const [allItems, setAllItems] = useState<SequenceListItem[]>([]);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [actionsOpen, setActionsOpen] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [dataQualityOpen, setDataQualityOpen] = useState(false);
  const [enrollModalId, setEnrollModalId] = useState<string | null>(null);
  const [enrollIdsRaw, setEnrollIdsRaw] = useState("");
  const [rowMenuId, setRowMenuId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [columns, setColumns] =
    useState<Record<SequenceColumnId, boolean>>(defaultColumnState);

  useEffect(() => {
    setColumns(loadColumnState());
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await listSequences();
      setAllItems(res.items ?? []);
      setError(null);
    } catch (err) {
      setAllItems([]);
      setError(errMessage(err, "Could not load sequences"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const items = useMemo(() => {
    let next = allItems;
    if (view === "active") {
      next = next.filter((s) => s.status?.toLowerCase() === "active");
    } else if (view === "draft") {
      next = next.filter((s) => s.status?.toLowerCase() === "draft");
    }
    if (appliedSearch) {
      const q = appliedSearch.toLowerCase();
      next = next.filter((s) => s.name.toLowerCase().includes(q));
    }
    if (statusFilter !== "all") {
      next = next.filter(
        (s) => s.status?.toLowerCase() === statusFilter,
      );
    }
    return next;
  }, [allItems, view, appliedSearch, statusFilter]);

  const dataQuality = useMemo(() => {
    const zeroSteps = items.filter((s) => stepsCount(s) === 0).length;
    return { zeroSteps };
  }, [items]);

  const visibleColumns = useMemo(
    () => SEQUENCE_TABLE_COLUMNS.filter((c) => columns[c.id]),
    [columns],
  );

  const tabs = useMemo(
    () =>
      SEQUENCE_VIEWS.map((id) => ({
        id,
        label: SEQUENCE_VIEW_LABELS[id],
      })),
    [],
  );

  const boardColumns: CrmBoardColumn<SequenceListItem>[] = useMemo(
    () =>
      SEQUENCE_BOARD_COLUMNS.map((col) => ({
        id: col.id,
        label: col.label,
        tone: col.tone,
        items: items.filter(
          (s) => normalizeBoardStatus(s.status) === col.id,
        ),
      })),
    [items],
  );

  const filterCount =
    (view !== "all" ? 1 : 0) + (statusFilter !== "all" ? 1 : 0);

  function persistColumns(next: Record<SequenceColumnId, boolean>) {
    setColumns(next);
    try {
      window.localStorage.setItem(COLUMNS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }

  function navigate(nextView: SequenceViewId, nextLayout: SequenceLayoutId) {
    router.replace(sequencesViewPath(nextView, nextLayout));
  }

  function changeViewType(type: "table" | "board") {
    navigate(view, sequenceViewTypeToLayout(type));
  }

  async function onCreateBlank() {
    setAddMenuOpen(false);
    setBusy(true);
    try {
      const seq = await createSequence({
        name: "New Sequence",
        steps: [],
      });
      router.push(sequenceEditorPath(seq.id));
    } catch (err) {
      setError(errMessage(err, "Could not create sequence"));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateTemplate(kind: "outbound" | "nurture") {
    setAddMenuOpen(false);
    setBusy(true);
    try {
      const seq = await createSequence({
        name:
          kind === "outbound"
            ? "Outbound intro"
            : "Nurture (3-step)",
        steps: kind === "outbound" ? TEMPLATE_OUTBOUND : TEMPLATE_NURTURE,
      });
      router.push(sequenceEditorPath(seq.id));
    } catch (err) {
      setError(errMessage(err, "Could not create sequence"));
    } finally {
      setBusy(false);
    }
  }

  async function onDuplicate(s: SequenceListItem) {
    setRowMenuId(null);
    setBusy(true);
    try {
      const detail = await getSequence(s.id);
      const copy = await createSequence({
        name: `${detail.name} (copy)`,
        steps: detail.steps.map((step, i) => ({
          ...step,
          id: undefined,
          position: i,
        })),
      });
      await load();
      router.push(sequenceEditorPath(copy.id));
    } catch (err) {
      setError(errMessage(err, "Duplicate failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onEnroll() {
    if (!enrollModalId) return;
    const ids = enrollIdsRaw
      .split(/[\s,;]+/)
      .map((x) => x.trim())
      .filter(Boolean);
    if (!ids.length) {
      setError("Enter at least one contact ID");
      return;
    }
    setBusy(true);
    try {
      const res = await enrollSequence(enrollModalId, { contact_ids: ids });
      setEnrollModalId(null);
      setEnrollIdsRaw("");
      setError(null);
      window.alert(`Enrolled ${res.enrolled} contact(s).`);
      await load();
    } catch (err) {
      setError(errMessage(err, "Enroll failed"));
    } finally {
      setBusy(false);
    }
  }

  function onExport() {
    const header = [
      "id",
      "name",
      "status",
      "steps",
      "active_enrollments",
      "updated_at",
    ];
    const lines = [
      header.join(","),
      ...items.map((s) =>
        [
          csvEscape(s.id),
          csvEscape(s.name),
          csvEscape(s.status || ""),
          String(stepsCount(s)),
          String(s.active_enrollments ?? 0),
          csvEscape(s.updated_at || ""),
        ].join(","),
      ),
    ];
    downloadBlob(
      new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" }),
      "sequences-export.csv",
    );
  }

  function unenrollLabel(s: SequenceListItem): string {
    const ext = s as SequenceListItem & {
      unenroll_on_reply?: boolean;
      unenroll_on_meeting?: boolean;
    };
    const parts: string[] = [];
    if (ext.unenroll_on_reply) parts.push("Reply");
    if (ext.unenroll_on_meeting) parts.push("Meeting");
    return parts.length ? parts.join(", ") : "—";
  }

  function cellValue(s: SequenceListItem, col: SequenceColumnId): string {
    switch (col) {
      case "name":
        return s.name;
      case "steps":
        return String(stepsCount(s));
      case "status":
        return s.status || "—";
      case "enrollments":
        return String(s.active_enrollments ?? 0);
      case "updated":
        return formatWhen(s.updated_at);
      case "unenroll":
        return unenrollLabel(s);
      default:
        return "—";
    }
  }

  const colSpan = 2 + visibleColumns.length;

  const emptyMessage =
    view !== "all" || appliedSearch || statusFilter !== "all"
      ? "No sequences match the current filters."
      : "Create a Sequence to connect with leads and customers at scale";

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
              Sequences
            </h1>
            <p className="mt-0.5 text-xs text-text-muted">
              Personalized multi-touch outreach with automated emails and task
              reminders.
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
                  <p className="border-t border-line px-3 py-2 text-xs text-text-soft">
                    Tip: open a sequence editor to see enrollments and step
                    performance.
                  </p>
                </div>
              ) : null}
            </div>
            <div className="relative">
              <Button
                disabled={busy}
                onClick={() => {
                  setAddMenuOpen((v) => !v);
                  setActionsOpen(false);
                }}
              >
                <Plus className="h-4 w-4" />
                Add sequence
                <ChevronDown className="h-3.5 w-3.5 opacity-80" />
              </Button>
              {addMenuOpen ? (
                <div className="absolute right-0 z-30 mt-1 w-52 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => void onCreateBlank()}
                  >
                    Create blank
                  </button>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => void onCreateTemplate("outbound")}
                  >
                    From template: Outbound intro
                  </button>
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                    onClick={() => void onCreateTemplate("nurture")}
                  >
                    From template: Nurture (3-step)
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
              if (isSequenceView(id)) navigate(id, layout);
            }}
            onAdd={() =>
              window.alert(
                "Custom sequence views are coming soon. Use All, Active, or Draft.",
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
                    {SEQUENCE_VIEW_LABELS[view]} (1)
                    <X className="h-3.5 w-3.5 text-text-soft" />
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
                  <option value="active">Active</option>
                  <option value="draft">Draft</option>
                  <option value="paused">Paused</option>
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
                {SEQUENCE_TABLE_COLUMNS.map((col) => (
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
              <p className="text-sm text-text-muted">
                Sequences with 0 steps:{" "}
                <strong className="text-text">{dataQuality.zeroSteps}</strong>
              </p>
            </div>
          ) : null}
        </div>

        {viewType === "board" ? (
          <div className="min-h-0 flex-1 border-t border-line px-3 pt-3">
            <CrmBoard
              columns={boardColumns}
              getKey={(s) => s.id}
              onMove={() => {
                /* status changes via editor */
              }}
              renderCard={(s) => (
                <SequenceBoardCard
                  sequence={s}
                  onOpen={() => router.push(sequenceEditorPath(s.id))}
                />
              )}
            />
          </div>
        ) : (
          <div className="min-h-0 flex-1 overflow-auto border-t border-line">
            {!items.length ? (
              <div className="px-6 py-16 text-center">
                <h3 className="text-base font-semibold text-text">
                  {emptyMessage}
                </h3>
                <ul className="mx-auto mt-4 max-w-lg space-y-2 text-left text-sm text-text-muted">
                  <li>Book more meetings with personalized sequences</li>
                  <li>Automate repetitive sales activities</li>
                  <li>Track enrollments and iterate messaging</li>
                </ul>
                <Button
                  className="mt-6"
                  disabled={busy}
                  onClick={() => void onCreateBlank()}
                >
                  Create a sequence
                </Button>
              </div>
            ) : (
              <table className="min-w-full text-left text-sm">
                <thead className="sticky top-0 z-10 border-b border-line bg-bg-muted text-xs uppercase tracking-wide text-text-soft">
                  <tr>
                    <th className="w-10 px-3 py-2" />
                    {visibleColumns.map((col) => (
                      <th key={col.id} className="px-3 py-2">
                        {col.label}
                      </th>
                    ))}
                    <th className="w-12 px-3 py-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {items.map((s) => (
                    <tr key={s.id} className="hover:bg-bg-muted/60">
                      <td className="px-3 py-2" />
                      {visibleColumns.map((col) => (
                        <td key={col.id} className="px-3 py-2">
                          {col.id === "name" ? (
                            <Link
                              href={sequenceEditorPath(s.id)}
                              className="font-medium text-text hover:text-info"
                            >
                              {s.name}
                            </Link>
                          ) : col.id === "status" ? (
                            <StatusPill tone={statusTone(s.status)}>
                              {s.status || "—"}
                            </StatusPill>
                          ) : (
                            <span className="text-text-muted">
                              {cellValue(s, col.id)}
                            </span>
                          )}
                        </td>
                      ))}
                      <td className="relative px-3 py-2">
                        <button
                          type="button"
                          className="rounded-[6px] px-2 py-1 text-xs text-text-muted hover:bg-bg-muted"
                          onClick={() =>
                            setRowMenuId((id) => (id === s.id ? null : s.id))
                          }
                        >
                          ⋯
                        </button>
                        {rowMenuId === s.id ? (
                          <div className="absolute right-2 z-20 mt-1 w-48 rounded-[8px] border border-line bg-white py-1 shadow-[var(--shadow)]">
                            <Link
                              href={sequenceEditorPath(s.id)}
                              className="block px-3 py-2 text-sm hover:bg-bg-muted"
                              onClick={() => setRowMenuId(null)}
                            >
                              Open editor
                            </Link>
                            <button
                              type="button"
                              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              onClick={() => {
                                setRowMenuId(null);
                                setEnrollModalId(s.id);
                              }}
                            >
                              Enroll contacts
                            </button>
                            <button
                              type="button"
                              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              onClick={() => void onDuplicate(s)}
                            >
                              Duplicate
                            </button>
                            <Link
                              href={`/app/sales/queue?source=sequence`}
                              className="block px-3 py-2 text-sm hover:bg-bg-muted"
                              onClick={() => setRowMenuId(null)}
                            >
                              Start in queue
                            </Link>
                          </div>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td colSpan={colSpan} className="px-3 py-2 text-xs text-text-soft">
                      {items.length} sequence{items.length === 1 ? "" : "s"}
                    </td>
                  </tr>
                </tfoot>
              </table>
            )}
          </div>
        )}
      </Panel>

      {enrollModalId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-[10px] border border-line bg-white p-5 shadow-[var(--shadow-md)]">
            <h3 className="text-sm font-semibold text-text">Enroll contacts</h3>
            <p className="mt-1 text-xs text-text-muted">
              Paste contact IDs separated by commas, spaces, or new lines.
            </p>
            <textarea
              className="mt-3 min-h-[100px] w-full rounded-[8px] border border-line px-3 py-2 text-sm"
              value={enrollIdsRaw}
              onChange={(e) => setEnrollIdsRaw(e.target.value)}
              placeholder="contact-uuid-1, contact-uuid-2"
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  setEnrollModalId(null);
                  setEnrollIdsRaw("");
                }}
              >
                Cancel
              </Button>
              <Button disabled={busy} onClick={() => void onEnroll()}>
                Enroll
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function SequenceBoardCard({
  sequence,
  onOpen,
}: {
  sequence: SequenceListItem;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      className="w-full text-left"
      onClick={onOpen}
    >
      <p className="text-sm font-bold text-text">{sequence.name}</p>
      <p className="mt-1 text-xs text-text-soft">
        {stepsCount(sequence)} steps · {sequence.active_enrollments ?? 0}{" "}
        enrolled
      </p>
    </button>
  );
}