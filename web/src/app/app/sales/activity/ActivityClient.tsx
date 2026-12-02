"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ApiError } from "@/lib/api/client";
import {
  listActivityFeed,
  type ActivityFeedItem,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

const VIEW_OPTIONS = [
  { id: "all", label: "All", types: undefined as string | undefined },
  { id: "calls", label: "Calls", types: "call" },
  { id: "emails", label: "Emails", types: "email" },
  { id: "tasks", label: "Tasks", types: "task" },
] as const;

const TYPE_FILTERS = [
  { id: "all", label: "All" },
  { id: "note", label: "Notes" },
  { id: "email", label: "Email" },
  { id: "call", label: "Calls" },
  { id: "task", label: "Tasks" },
  { id: "meeting", label: "Meetings" },
  { id: "message", label: "Messages" },
  { id: "system", label: "System" },
];

const SEQUENCE_FILTERS = [
  { id: "all", label: "Sequence enrollment ▾" },
  { id: "in_sequence", label: "In a sequence" },
  { id: "not_in_sequence", label: "Not in a sequence" },
];

type LayoutMode = "timeline" | "table";

const TABLE_COLUMNS = [
  { id: "contact", label: "Contact", default: true },
  { id: "subject", label: "Subject", default: true },
  { id: "type", label: "Type", default: true },
  { id: "when", label: "When", default: true },
] as const;

type ColumnId = (typeof TABLE_COLUMNS)[number]["id"];

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function SalesActivityFeedPage() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const viewParam = searchParams.get("view") || "all";
  const viewId = VIEW_OPTIONS.some((v) => v.id === viewParam)
    ? viewParam
    : "all";

  const [items, setItems] = useState<ActivityFeedItem[]>([]);
  const [nextBefore, setNextBefore] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [type, setType] = useState("all");
  const [sequenceEnrollment, setSequenceEnrollment] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [layout, setLayout] = useState<LayoutMode>("timeline");
  const [columns, setColumns] = useState<Record<ColumnId, boolean>>(() =>
    Object.fromEntries(TABLE_COLUMNS.map((c) => [c.id, c.default])) as Record<
      ColumnId,
      boolean
    >,
  );

  const viewActivityType = useMemo(() => {
    const v = VIEW_OPTIONS.find((x) => x.id === viewId);
    return v?.types;
  }, [viewId]);

  const load = useCallback(
    async (opts?: { before?: string; append?: boolean }) => {
      setBusy(true);
      try {
        const activityType =
          viewActivityType ?? (type === "all" ? undefined : type);
        const res = await listActivityFeed({
          q: q || undefined,
          activity_type: activityType,
          sequence_enrollment:
            sequenceEnrollment === "all" ? undefined : sequenceEnrollment,
          before: opts?.before,
          limit: 40,
        });
        setItems((prev) =>
          opts?.append ? [...prev, ...(res.items ?? [])] : res.items ?? [],
        );
        setNextBefore(res.next_before);
        setError(null);
      } catch (err) {
        if (!opts?.append) setItems([]);
        setError(errMessage(err, "Failed to load activity feed"));
      } finally {
        setBusy(false);
      }
    },
    [q, type, sequenceEnrollment, viewActivityType],
  );

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  function setView(id: string) {
    const qs = new URLSearchParams(searchParams.toString());
    if (id === "all") qs.delete("view");
    else qs.set("view", id);
    router.replace(
      `/app/sales/activity${qs.toString() ? `?${qs}` : ""}`,
    );
  }

  function exportCsv() {
    const rows = [
      ["contact", "subject", "type", "occurred_at"],
      ...items.map((item) => [
        item.contact.full_name || item.contact.email || item.contact.id,
        item.subject || "",
        item.activity_type,
        item.occurred_at || "",
      ]),
    ];
    const csv = rows
      .map((r) =>
        r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(","),
      )
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "activity-feed.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  function clearFilters() {
    setQ("");
    setType("all");
    setSequenceEnrollment("all");
    setView("all");
  }

  function applyFilters() {
    void load();
  }

  return (
    <div className="space-y-4 p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-text">Activity Feed</h2>
          <p className="text-xs text-text-muted">
            Recent CRM communication and timeline events across contacts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search contacts or subjects"
            className="h-9 min-w-[200px] rounded-[6px] border border-line bg-white px-3 text-sm"
          />
          <button
            type="button"
            disabled={busy}
            onClick={applyFilters}
            className="h-9 rounded-full bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
          >
            Apply filters
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-semibold uppercase text-text-soft">
          View
        </span>
        {VIEW_OPTIONS.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setView(f.id)}
            className={`rounded-full px-3 py-1.5 text-xs ${
              viewId === f.id
                ? "bg-bg-muted font-semibold text-text"
                : "text-text-muted hover:bg-bg-muted"
            }`}
          >
            {f.label}
          </button>
        ))}
        <details className="relative ml-auto">
          <summary className="cursor-pointer list-none rounded-full border border-line px-3 py-1.5 text-xs">
            Actions ⋯
          </summary>
          <div className="absolute right-0 z-10 mt-1 w-44 rounded-[8px] border border-line bg-white p-2 shadow-sm">
            <button
              type="button"
              className="block w-full rounded-[6px] px-2 py-1.5 text-left text-xs hover:bg-bg-muted"
              onClick={exportCsv}
            >
              Export CSV
            </button>
            <Link
              href="/app/sales/sequences"
              className="block rounded-[6px] px-2 py-1.5 text-xs hover:bg-bg-muted"
            >
              Open sequences
            </Link>
            <button
              type="button"
              className="block w-full rounded-[6px] px-2 py-1.5 text-left text-xs hover:bg-bg-muted"
              onClick={clearFilters}
            >
              Clear filters
            </button>
          </div>
        </details>
        <button
          type="button"
          onClick={() =>
            setLayout((l) => (l === "timeline" ? "table" : "timeline"))
          }
          className="rounded-full border border-line px-3 py-1.5 text-xs"
        >
          {layout === "timeline" ? "Table" : "Timeline"}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 rounded-[10px] border border-line bg-white p-3">
        <span className="mr-1 text-[11px] font-semibold uppercase text-text-soft">
          Activity type
        </span>
        {TYPE_FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setType(f.id)}
            className={`rounded-full px-3 py-1.5 text-xs transition ${
              type === f.id
                ? "bg-bg-muted font-semibold text-text"
                : "text-text-muted hover:bg-bg-muted"
            }`}
          >
            {f.label}
          </button>
        ))}
        <select
          className="ml-2 rounded-full border border-line px-3 py-1.5 text-xs"
          value={sequenceEnrollment}
          onChange={(e) => setSequenceEnrollment(e.target.value)}
          aria-label="Sequence enrollment"
        >
          {SEQUENCE_FILTERS.map((f) => (
            <option key={f.id} value={f.id}>
              {f.label}
            </option>
          ))}
        </select>
        {layout === "table" ? (
          <details className="relative ml-2">
            <summary className="cursor-pointer list-none text-xs text-info">
              Edit columns
            </summary>
            <div className="absolute z-10 mt-1 w-40 rounded-[8px] border border-line bg-white p-2 shadow-sm">
              {TABLE_COLUMNS.map((c) => (
                <label
                  key={c.id}
                  className="flex items-center gap-2 py-1 text-xs"
                >
                  <input
                    type="checkbox"
                    checked={columns[c.id]}
                    onChange={(e) =>
                      setColumns((col) => ({
                        ...col,
                        [c.id]: e.target.checked,
                      }))
                    }
                  />
                  {c.label}
                </label>
              ))}
            </div>
          </details>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      {layout === "timeline" ? (
        <ul className="divide-y divide-line rounded-[10px] border border-line">
          {items.map((item) => (
            <ActivityRow
              key={item.id}
              item={item}
              variant="timeline"
            />
          ))}
          {!items.length && !busy ? (
            <li className="px-4 py-10 text-center text-sm text-text-soft">
              No activities yet. Log notes on contacts or sync Gmail to populate
              this feed.
            </li>
          ) : null}
        </ul>
      ) : (
        <div className="overflow-x-auto rounded-[10px] border border-line">
          <table className="w-full text-sm">
            <thead className="border-b border-line bg-bg-muted/50 text-left text-xs uppercase text-text-soft">
              <tr>
                {columns.contact ? <th className="px-3 py-2">Contact</th> : null}
                {columns.subject ? <th className="px-3 py-2">Subject</th> : null}
                {columns.type ? <th className="px-3 py-2">Type</th> : null}
                {columns.when ? <th className="px-3 py-2">When</th> : null}
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {items.map((item) => (
                <ActivityRow
                  key={item.id}
                  item={item}
                  variant="table"
                  columns={columns}
                />
              ))}
            </tbody>
          </table>
          {!items.length && !busy ? (
            <p className="px-4 py-10 text-center text-sm text-text-soft">
              No activities
            </p>
          ) : null}
        </div>
      )}

      {nextBefore ? (
        <button
          type="button"
          disabled={busy}
          onClick={() => void load({ before: nextBefore, append: true })}
          className="h-9 rounded-full border border-line-strong bg-white px-4 text-sm text-text hover:bg-bg-muted disabled:opacity-50"
        >
          Load more
        </button>
      ) : null}
    </div>
  );
}

function ActivityRow({
  item,
  variant,
  columns,
}: {
  item: ActivityFeedItem;
  variant: "timeline" | "table";
  columns?: Record<ColumnId, boolean>;
}) {
  const name =
    item.contact.full_name ||
    item.contact.email ||
    item.contact.phone_e164 ||
    "Contact";

  const actions = (
    <div className="flex flex-wrap gap-2 text-xs">
      <Link
        href={`/app/contacts/${item.contact.id}`}
        className="text-info"
      >
        Open contact
      </Link>
      <Link
        href={`/app/sales/sequences?enroll=${item.contact.id}`}
        className="text-info"
      >
        Enroll sequence
      </Link>
      <Link
        href={`/app/sales/queue?source=tasks`}
        className="text-info"
      >
        Add to queue
      </Link>
    </div>
  );

  if (variant === "table") {
    const col = columns ?? {
      contact: true,
      subject: true,
      type: true,
      when: true,
    };
    return (
      <tr className="hover:bg-bg-muted/40">
        {col.contact ? (
          <td className="px-3 py-2">
            <Link
              href={`/app/contacts/${item.contact.id}`}
              className="font-medium text-info"
            >
              {name}
            </Link>
          </td>
        ) : null}
        {col.subject ? (
          <td className="px-3 py-2 text-text">{item.subject || "—"}</td>
        ) : null}
        {col.type ? (
          <td className="px-3 py-2 text-text-soft">
            {item.category || item.activity_type}
          </td>
        ) : null}
        {col.when ? (
          <td className="px-3 py-2 text-text-soft">
            {item.occurred_at
              ? new Date(item.occurred_at).toLocaleString()
              : "—"}
          </td>
        ) : null}
        <td className="px-3 py-2">{actions}</td>
      </tr>
    );
  }

  return (
    <li className="px-4 py-3 hover:bg-bg-muted/60">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link
            href={`/app/contacts/${item.contact.id}`}
            className="text-sm font-semibold text-info hover:underline"
          >
            {name}
          </Link>
          <p className="mt-0.5 text-sm text-text">
            {item.subject || item.activity_type}
          </p>
          {item.body ? (
            <p className="mt-1 line-clamp-2 text-xs text-text-muted">
              {item.body}
            </p>
          ) : null}
          <div className="mt-2">{actions}</div>
        </div>
        <div className="text-right">
          <span className="inline-flex rounded-full bg-bg-muted px-2 py-0.5 text-[11px] uppercase tracking-wide text-text-soft">
            {item.category || item.activity_type}
          </span>
          <p className="mt-1 text-xs text-text-soft">
            {item.occurred_at
              ? new Date(item.occurred_at).toLocaleString()
              : "—"}
          </p>
        </div>
      </div>
    </li>
  );
}