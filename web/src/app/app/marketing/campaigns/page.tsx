"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Folder,
  MoreHorizontal,
  Plus,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { ApiError } from "@/lib/api/client";
import {
  cloneMarketingCampaign,
  createCampaignFolder,
  deleteCampaign,
  listCampaignFolders,
  listCampaigns,
  updateCampaign,
  type CampaignFolderItem,
  type CampaignItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";
import { CreateCampaignDialog } from "@/components/marketing/CreateCampaignDialog";

type ViewId = "all" | "quarter" | "recent" | "deleted";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketingCampaignsTablePage() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const [items, setItems] = useState<CampaignItem[]>([]);
  const [folders, setFolders] = useState<CampaignFolderItem[]>([]);
  const [view, setView] = useState<ViewId>("all");
  const [search, setSearch] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [showFolders, setShowFolders] = useState(false);
  const [folderName, setFolderName] = useState("");
  const [menuId, setMenuId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [cRes, fRes] = await Promise.all([
        listCampaigns(),
        listCampaignFolders().catch(() => ({ items: [] as CampaignFolderItem[] })),
      ]);
      setItems(cRes.items ?? []);
      setFolders(fRes.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load campaigns"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const filtered = useMemo(() => {
    let rows = [...items];
    if (view === "deleted") {
      rows = rows.filter((c) => (c.status || "").toLowerCase() === "deleted");
    } else {
      rows = rows.filter((c) => (c.status || "").toLowerCase() !== "deleted");
    }
    if (view === "recent") {
      rows = rows
        .slice()
        .sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""))
        .slice(0, 20);
    }
    if (view === "quarter") {
      const now = new Date();
      const qStart = new Date(now.getFullYear(), Math.floor(now.getMonth() / 3) * 3, 1);
      rows = rows.filter((c) => {
        const d = c.start_at || c.created_at;
        return d ? new Date(d) >= qStart : true;
      });
    }
    if (statusFilter !== "all") {
      rows = rows.filter((c) => (c.status || "").toLowerCase() === statusFilter);
    }
    if (ownerFilter === "mine") {
      rows = rows.filter((c) => !!c.owner_id);
    }
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      rows = rows.filter((c) => c.name.toLowerCase().includes(q));
    }
    return rows;
  }, [items, view, search, ownerFilter, statusFilter]);

  async function onClone(id: string) {
    setBusy(true);
    try {
      const c = await cloneMarketingCampaign(id);
      await load();
      router.push(`/app/marketing/campaigns/${c.id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Clone failed"));
    } finally {
      setBusy(false);
      setMenuId(null);
    }
  }

  async function onDelete(id: string) {
    if (!confirm("Delete this campaign?")) return;
    setBusy(true);
    try {
      await deleteCampaign(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    } finally {
      setBusy(false);
      setMenuId(null);
    }
  }

  async function onMoveFolder(id: string, folderId: string | null) {
    setBusy(true);
    try {
      await updateCampaign(id, { folder_id: folderId });
      await load();
    } catch (err) {
      setError(errMessage(err, "Move failed"));
    } finally {
      setBusy(false);
      setMenuId(null);
    }
  }

  async function onCreateFolder() {
    if (!folderName.trim()) return;
    try {
      await createCampaignFolder({ name: folderName.trim() });
      setFolderName("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not create folder"));
    }
  }

  const views: Array<{ id: ViewId; label: string }> = [
    { id: "all", label: "All campaigns" },
    { id: "quarter", label: "Starting this quarter" },
    { id: "recent", label: "Recently created" },
    { id: "deleted", label: "Deleted" },
  ];

  return (
    <div className="space-y-4 p-5">
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-text">
          Campaigns{" "}
          <span className="text-sm font-normal text-text-soft">
            {filtered.length} campaign{filtered.length === 1 ? "" : "s"}
          </span>
        </h2>
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
        >
          Create campaign
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-b border-line pb-2">
        {views.map((v) => (
          <button
            key={v.id}
            type="button"
            onClick={() => setView(v.id)}
            className={`rounded-[6px] px-3 py-1.5 text-sm ${
              view === v.id
                ? "bg-bg-muted font-semibold text-text"
                : "text-text-muted hover:text-text"
            }`}
          >
            {v.label}
          </button>
        ))}
        <button
          type="button"
          className="inline-flex items-center gap-1 rounded-[6px] px-2 py-1.5 text-sm text-text-muted"
          title="Add view (scaffold)"
        >
          <Plus className="h-3.5 w-3.5" />
          Add view ({views.length}/50)
        </button>
        <span className="text-sm text-info">All views</span>
        <button
          type="button"
          onClick={() => setShowFolders((s) => !s)}
          className="ml-auto inline-flex items-center gap-1 rounded-[6px] border border-line px-2.5 py-1.5 text-sm"
        >
          <Folder className="h-3.5 w-3.5" />
          Folders
        </button>
      </div>

      {showFolders ? (
        <div className="rounded-[8px] border border-line p-3">
          <div className="flex flex-wrap gap-2">
            {folders.map((f) => (
              <span
                key={f.id}
                className="rounded-full border border-line px-3 py-1 text-xs"
              >
                {f.name}
              </span>
            ))}
            {!folders.length ? (
              <span className="text-xs text-text-soft">No folders yet</span>
            ) : null}
          </div>
          <div className="mt-2 flex gap-2">
            <input
              value={folderName}
              onChange={(e) => setFolderName(e.target.value)}
              placeholder="New folder name"
              className="h-8 flex-1 rounded-[6px] border border-line px-2 text-sm"
            />
            <button
              type="button"
              onClick={() => void onCreateFolder()}
              className="h-8 rounded-[6px] border border-line px-3 text-sm"
            >
              Create folder
            </button>
          </div>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm text-text-muted">
          Campaign owner
          <select
            value={ownerFilter}
            onChange={(e) => setOwnerFilter(e.target.value)}
            className="ml-2 h-8 rounded-[6px] border border-line px-2 text-sm"
          >
            <option value="all">All</option>
            <option value="mine">Me</option>
          </select>
        </label>
        <label className="text-sm text-text-muted">
          Status
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="ml-2 h-8 rounded-[6px] border border-line px-2 text-sm"
          >
            <option value="all">All</option>
            <option value="draft">Draft</option>
            <option value="planned">Planned</option>
            <option value="running">Running</option>
            <option value="paused">Paused</option>
          </select>
        </label>
        <button
          type="button"
          onClick={() => setShowAdvanced((s) => !s)}
          className="inline-flex items-center gap-1 rounded-[6px] border border-line px-2.5 py-1.5 text-sm"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          Advanced filters
        </button>
        <div className="relative ml-auto">
          <Search className="pointer-events-none absolute left-2 top-2 h-4 w-4 text-text-soft" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search campaigns"
            className="h-8 w-48 rounded-[6px] border border-line pl-8 pr-2 text-sm sm:w-64"
          />
        </div>
        <details className="relative">
          <summary className="cursor-pointer list-none rounded-[6px] border border-line px-3 py-1.5 text-sm">
            Actions
          </summary>
          <div className="absolute right-0 z-10 mt-1 w-44 rounded-[8px] border border-line bg-white py-1 shadow-lg">
            <button
              type="button"
              className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
              onClick={() => {
                const blob = new Blob([JSON.stringify(filtered, null, 2)], {
                  type: "application/json",
                });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = "campaigns-export.json";
                a.click();
                URL.revokeObjectURL(url);
              }}
            >
              Export campaigns
            </button>
            <button
              type="button"
              className="block w-full px-3 py-2 text-left text-sm text-text-muted"
              disabled
            >
              Edit columns
            </button>
          </div>
        </details>
      </div>

      {showAdvanced ? (
        <div className="rounded-[8px] border border-line p-3 text-sm">
          <p className="font-medium">All filters</p>
          <p className="mt-1 text-text-muted">
            This view has no advanced filters.{" "}
            <button type="button" className="text-info">
              Add filter
            </button>
          </p>
        </div>
      ) : null}

      <div className="overflow-x-auto rounded-[10px] border border-line">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line bg-bg-muted/50 text-xs text-text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Campaign name</th>
              <th className="px-3 py-2 font-medium">Running</th>
              <th className="px-3 py-2 font-medium">Marketing channels</th>
              <th className="px-3 py-2 font-medium">Contacts Influenced</th>
              <th className="px-3 py-2 font-medium">Campaign owner</th>
              <th className="px-3 py-2 font-medium">Updated</th>
              <th className="px-3 py-2 font-medium">Insight status</th>
              <th className="px-3 py-2 font-medium" />
            </tr>
          </thead>
          <tbody>
            {filtered.map((c) => (
              <tr key={c.id} className="border-b border-line last:border-0">
                <td className="px-3 py-2">
                  <Link
                    href={`/app/marketing/campaigns/${c.id}?view=canvas`}
                    className="font-medium text-text hover:underline"
                  >
                    {c.name}
                  </Link>
                  <div className="mt-1 flex gap-2 text-xs">
                    <Link
                      href={`/app/marketing/analyze`}
                      className="text-info hover:underline"
                    >
                      Analyze
                    </Link>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void onClone(c.id)}
                      className="text-info hover:underline disabled:opacity-50"
                    >
                      Clone
                    </button>
                  </div>
                </td>
                <td className="px-3 py-2 capitalize text-text-muted">{c.status}</td>
                <td className="px-3 py-2 capitalize text-text-muted">{c.channel}</td>
                <td className="px-3 py-2 text-text-muted">
                  {c.stats?.sent ?? c.stats?.influenced ?? 0}
                </td>
                <td className="px-3 py-2 text-text-muted">
                  {c.owner_id ? "Assigned" : "—"}
                </td>
                <td className="px-3 py-2 text-xs text-text-soft">
                  {c.updated_at
                    ? new Date(c.updated_at).toLocaleString()
                    : "—"}
                </td>
                <td className="px-3 py-2 text-text-soft">—</td>
                <td className="relative px-3 py-2">
                  <button
                    type="button"
                    aria-label="Row actions"
                    onClick={() => setMenuId(menuId === c.id ? null : c.id)}
                    className="rounded-[6px] p-1 hover:bg-bg-muted"
                  >
                    <MoreHorizontal className="h-4 w-4" />
                  </button>
                  {menuId === c.id ? (
                    <div className="absolute right-3 z-10 mt-1 w-48 rounded-[8px] border border-line bg-white py-1 shadow-lg">
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        onClick={() =>
                          router.push(
                            `/app/marketing/campaigns/${c.id}?view=canvas`,
                          )
                        }
                      >
                        Edit in canvas
                      </button>
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        onClick={() => router.push(`/app/marketing/analyze`)}
                      >
                        Analyze
                      </button>
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        onClick={() => void onClone(c.id)}
                      >
                        Clone
                      </button>
                      <div className="border-t border-line my-1" />
                      {folders.map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                          onClick={() => void onMoveFolder(c.id, f.id)}
                        >
                          Move to {f.name}
                        </button>
                      ))}
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        onClick={() => void onMoveFolder(c.id, null)}
                      >
                        Remove from folder
                      </button>
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left text-sm text-orange hover:bg-bg-muted"
                        onClick={() => void onDelete(c.id)}
                      >
                        Delete
                      </button>
                      <Link
                        href={`/app/campaigns`}
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                        onClick={() => setMenuId(null)}
                      >
                        WhatsApp run controls
                      </Link>
                    </div>
                  ) : null}
                </td>
              </tr>
            ))}
            {!filtered.length ? (
              <tr>
                <td colSpan={8} className="px-4 py-12 text-center">
                  <h3 className="text-sm font-semibold">
                    Your next campaign starts here.
                  </h3>
                  <p className="mt-1 text-sm text-text-muted">
                    Campaigns connect your assets, data, and insights.
                  </p>
                  <button
                    type="button"
                    onClick={() => setCreateOpen(true)}
                    className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
                  >
                    Create campaign
                  </button>
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      <CreateCampaignDialog open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  );
}
