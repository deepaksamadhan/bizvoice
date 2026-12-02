"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FolderPlus, GitBranch, MoreHorizontal, Search } from "lucide-react";
import { AutomationShell } from "@/components/automation/AutomationShell";
import { CreateWorkflowWizard } from "@/components/automation/CreateWorkflowWizard";
import { StatusPill } from "@/components/StatusPill";
import {
  buildDefaultGraph,
  definitionFromGraph,
} from "@/components/workflows/flowModel";
import { ApiError } from "@/lib/api/client";
import {
  cloneWorkflow,
  createWorkflow,
  createWorkflowFolder,
  deleteWorkflow,
  listWorkflowFolders,
  listWorkflows,
  restoreWorkflow,
  updateWorkflow,
  type WorkflowFolder,
  type WorkflowItem,
} from "@/lib/api/workflows";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type ViewKey = "all" | "needs_review" | "unused" | "deleted";

function WorkflowsPageInner() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const [items, setItems] = useState<WorkflowItem[]>([]);
  const [counts, setCounts] = useState({
    all: 0,
    needs_review: 0,
    unused: 0,
    deleted: 0,
  });
  const [folders, setFolders] = useState<WorkflowFolder[]>([]);
  const [view, setView] = useState<ViewKey>(
    (search.get("view") as ViewKey) || "all",
  );
  const [q, setQ] = useState("");
  const [onOff, setOnOff] = useState<"all" | "on" | "off">("all");
  const [objectType, setObjectType] = useState("");
  const [actionType, setActionType] = useState("");
  const [folderId, setFolderId] = useState("");
  const [showFolders, setShowFolders] = useState(false);
  const [newFolder, setNewFolder] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [menuId, setMenuId] = useState<string | null>(null);
  const [wizardOpen, setWizardOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const autoCreateHandled = useRef(false);

  const load = useCallback(async () => {
    try {
      const [body, folderBody] = await Promise.all([
        listWorkflows({
          view,
          q: q || undefined,
          on_or_off: onOff,
          object_type: objectType || undefined,
          action_type: actionType || undefined,
          folder_id: folderId || undefined,
        }),
        listWorkflowFolders().catch(() => ({ items: [] as WorkflowFolder[] })),
      ]);
      setItems(body.items ?? []);
      if (body.counts) setCounts(body.counts);
      setFolders(folderBody.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load workflows"));
    }
  }, [view, q, onOff, objectType, actionType, folderId]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    const v = search.get("view") as ViewKey | null;
    if (v && v !== view) setView(v);
  }, [search, view]);

  useEffect(() => {
    if (!openMenuListenerNeeded(menuId)) return;
    function onDoc(e: MouseEvent) {
      if (!menuRef.current?.contains(e.target as Node)) setMenuId(null);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [menuId]);

  // Agent Hub / Create ▾ deep-links
  useEffect(() => {
    if (!ready || !tenantId || autoCreateHandled.current) return;
    const create = search.get("create");
    if (!create) return;
    autoCreateHandled.current = true;

    // From scratch → HubSpot-style enrollment wizard
    if (create === "blank") {
      setWizardOpen(true);
      router.replace("/app/workflows");
      return;
    }

    void (async () => {
      setBusy(true);
      try {
        // Agent Hub create=1 → criteria + contact event, empty canvas
        const trigger = create === "1" ? "contact.created" : create;
        const g = buildDefaultGraph(trigger, [], { configured: true });
        const definition = definitionFromGraph(trigger, g.nodes, g.edges);
        const created = await createWorkflow({
          name:
            create === "1"
              ? "Contact event workflow"
              : `New ${trigger} workflow`,
          trigger_type: trigger,
          definition,
          created_in: "workflows",
        });
        router.replace(`/app/workflows/${created.workflow.id}`);
      } catch (err) {
        setError(errMessage(err, "Create failed"));
        setBusy(false);
      }
    })();
  }, [ready, tenantId, search, router]);

  const objectOptions = useMemo(() => {
    const set = new Set(
      items.map((w) => (w.trigger_type || "").split(".")[0]).filter(Boolean),
    );
    return Array.from(set).sort();
  }, [items]);

  async function onClone(id: string) {
    setBusy(true);
    try {
      const res = await cloneWorkflow(id);
      router.push(`/app/workflows/${res.workflow.id}`);
    } catch (err) {
      setError(errMessage(err, "Clone failed"));
      setBusy(false);
    }
  }

  async function onToggle(w: WorkflowItem) {
    setBusy(true);
    try {
      await updateWorkflow(w.id, {
        status: w.status === "active" ? "paused" : "active",
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not update status"));
    } finally {
      setBusy(false);
      setMenuId(null);
    }
  }

  async function onDelete(id: string) {
    setBusy(true);
    try {
      await deleteWorkflow(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    } finally {
      setBusy(false);
      setMenuId(null);
    }
  }

  async function onRestore(id: string) {
    setBusy(true);
    try {
      await restoreWorkflow(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Restore failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateFolder() {
    if (!newFolder.trim()) return;
    try {
      await createWorkflowFolder(newFolder.trim());
      setNewFolder("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not create folder"));
    }
  }

  async function moveToFolder(workflowId: string, nextFolderId: string | null) {
    try {
      await updateWorkflow(workflowId, { folder_id: nextFolderId });
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not move workflow"));
    } finally {
      setMenuId(null);
    }
  }

  const views: { key: ViewKey; label: string; count?: number }[] = [
    { key: "all", label: "All workflows", count: counts.all },
    { key: "needs_review", label: "Needs review", count: counts.needs_review },
    { key: "unused", label: "Unused", count: counts.unused },
    { key: "deleted", label: "Deleted", count: counts.deleted },
  ];

  return (
    <AutomationShell subtitle="Organize and manage workflows — filters, folders, and health views.">
      <CreateWorkflowWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
      />
      <div className="space-y-4 p-5">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <div className="rounded-[10px] border border-[#D0E8F5] bg-[#F3F9FC] px-4 py-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-semibold text-text">
                Create workflows in the new builder in Agent Hub
              </p>
              <p className="text-xs text-text-muted">
                Automate CRM and third-party data with agents and workflows in one
                canvas.
              </p>
            </div>
            <Link
              href="/app/agent-hub"
              className="inline-flex h-8 items-center justify-center rounded-full border border-line bg-white px-3 text-xs font-semibold"
            >
              Open Agent Hub
            </Link>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {views.map((v) => (
            <button
              key={v.key}
              type="button"
              onClick={() => setView(v.key)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium ${
                view === v.key
                  ? "bg-text text-white"
                  : "border border-line bg-white text-text-muted hover:text-text"
              }`}
            >
              {v.label}
              {typeof v.count === "number" ? ` (${v.count})` : ""}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setShowFolders((s) => !s)}
            className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-full border border-line px-3 text-xs font-medium"
          >
            <FolderPlus className="h-3.5 w-3.5" />
            Folders
          </button>
        </div>

        {showFolders ? (
          <div className="rounded-[10px] border border-line bg-white p-3">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setFolderId("")}
                className={`rounded-full px-3 py-1 text-xs ${
                  !folderId ? "bg-bg-muted font-semibold" : "border border-line"
                }`}
              >
                All folders
              </button>
              {folders.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFolderId(f.id)}
                  className={`rounded-full px-3 py-1 text-xs ${
                    folderId === f.id
                      ? "bg-bg-muted font-semibold"
                      : "border border-line"
                  }`}
                >
                  {f.name}
                </button>
              ))}
            </div>
            <div className="mt-3 flex gap-2">
              <input
                value={newFolder}
                onChange={(e) => setNewFolder(e.target.value)}
                placeholder="New folder name"
                className="h-8 flex-1 rounded-[6px] border border-line px-2 text-xs"
              />
              <button
                type="button"
                onClick={() => void onCreateFolder()}
                className="h-8 rounded-full bg-primary px-3 text-xs font-bold text-white"
              >
                Create folder
              </button>
            </div>
          </div>
        ) : null}

        <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-soft" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search workflows"
              className="h-9 w-full rounded-[6px] border border-line pl-9 pr-3 text-sm"
            />
          </div>
          <select
            value={onOff}
            onChange={(e) => setOnOff(e.target.value as "all" | "on" | "off")}
            className="h-9 rounded-[6px] border border-line px-2 text-sm"
          >
            <option value="all">On or Off · All Statuses</option>
            <option value="on">On</option>
            <option value="off">Off</option>
          </select>
          <select
            value={objectType}
            onChange={(e) => setObjectType(e.target.value)}
            className="h-9 rounded-[6px] border border-line px-2 text-sm"
          >
            <option value="">Object Type</option>
            {objectOptions.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
            {["contact", "company", "deal", "ticket", "task", "email"].map(
              (o) =>
                objectOptions.includes(o) ? null : (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ),
            )}
          </select>
          <select
            value={actionType}
            onChange={(e) => setActionType(e.target.value)}
            className="h-9 rounded-[6px] border border-line px-2 text-sm"
          >
            <option value="">Action type</option>
            {[
              "task.create",
              "email.send",
              "delay",
              "notification.create",
              "crm.log_activity",
              "branch.if_else",
            ].map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </div>

        <ul className="divide-y divide-line rounded-[12px] border border-line bg-white">
          {items.map((w) => (
            <li
              key={w.id}
              className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-[8px] bg-bg-muted">
                  <GitBranch className="h-4 w-4 text-text-muted" />
                </div>
                <div className="min-w-0">
                  <Link
                    href={`/app/workflows/${w.id}`}
                    className="truncate text-sm font-semibold text-text hover:underline"
                  >
                    {w.name}
                  </Link>
                  <p className="text-xs text-text-soft">
                    {w.trigger_type}
                    {w.created_in ? ` · ${w.created_in}` : ""}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill tone={w.status === "active" ? "success" : "muted"}>
                  {w.status === "active" ? "On" : "Off"}
                </StatusPill>
                {view === "deleted" ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onRestore(w.id)}
                    className="h-8 rounded-full border border-line px-3 text-xs font-semibold"
                  >
                    Restore
                  </button>
                ) : (
                  <>
                    <Link
                      href={`/app/workflows/${w.id}`}
                      className="inline-flex h-8 items-center rounded-full border border-line px-3 text-xs font-semibold"
                    >
                      Edit workflow
                    </Link>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onClone(w.id)}
                      className="h-8 rounded-full border border-line px-3 text-xs font-semibold"
                    >
                      Clone
                    </button>
                    <div className="relative" ref={menuId === w.id ? menuRef : undefined}>
                      <button
                        type="button"
                        onClick={() =>
                          setMenuId((cur) => (cur === w.id ? null : w.id))
                        }
                        className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-line"
                        aria-label="More"
                      >
                        <MoreHorizontal className="h-4 w-4" />
                      </button>
                      {menuId === w.id ? (
                        <div
                          role="menu"
                          className="absolute right-0 z-20 mt-1 w-48 overflow-hidden rounded-[8px] border border-line bg-white shadow-lg"
                        >
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-xs hover:bg-bg-muted"
                            onClick={() => void onToggle(w)}
                          >
                            {w.status === "active" ? "Turn off" : "Turn on"}
                          </button>
                          <Link
                            href={`/app/workflows/${w.id}`}
                            className="block px-3 py-2 text-xs hover:bg-bg-muted"
                            onClick={() => setMenuId(null)}
                          >
                            View details
                          </Link>
                          {folders.map((f) => (
                            <button
                              key={f.id}
                              type="button"
                              className="block w-full px-3 py-2 text-left text-xs hover:bg-bg-muted"
                              onClick={() => void moveToFolder(w.id, f.id)}
                            >
                              Move to {f.name}
                            </button>
                          ))}
                          {w.folder_id ? (
                            <button
                              type="button"
                              className="block w-full px-3 py-2 text-left text-xs hover:bg-bg-muted"
                              onClick={() => void moveToFolder(w.id, null)}
                            >
                              Remove from folder
                            </button>
                          ) : null}
                          <button
                            type="button"
                            className="block w-full px-3 py-2 text-left text-xs text-orange hover:bg-bg-muted"
                            onClick={() => void onDelete(w.id)}
                          >
                            Delete
                          </button>
                        </div>
                      ) : null}
                    </div>
                  </>
                )}
              </div>
            </li>
          ))}
          {!items.length ? (
            <li className="px-4 py-12 text-center text-sm text-text-soft">
              {view === "deleted"
                ? "No deleted workflows in the retention window."
                : view === "needs_review"
                  ? "No workflows need review."
                  : view === "unused"
                    ? "No unused workflows."
                    : "No workflows yet — create from scratch or from a template."}
            </li>
          ) : null}
        </ul>
      </div>
    </AutomationShell>
  );
}

function openMenuListenerNeeded(menuId: string | null) {
  return Boolean(menuId);
}

export default function WorkflowsPage() {
  return (
    <Suspense fallback={<div className="p-5 text-sm text-text-muted">Loading…</div>}>
      <WorkflowsPageInner />
    </Suspense>
  );
}
