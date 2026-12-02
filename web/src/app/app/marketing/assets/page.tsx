"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api/client";
import {
  listCampaigns,
  listMarketingAssets,
  type CampaignAssetItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketingAssetsPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<CampaignAssetItem[]>([]);
  const [campaignNames, setCampaignNames] = useState<Record<string, string>>({});
  const [mode, setMode] = useState<"all" | "single">("all");
  const [status, setStatus] = useState("all");
  const [assetType, setAssetType] = useState("all");
  const [campaignId, setCampaignId] = useState("all");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void (async () => {
      try {
        const [aRes, cRes] = await Promise.all([
          listMarketingAssets(),
          listCampaigns().catch(() => ({ items: [] })),
        ]);
        setItems(aRes.items ?? []);
        const map: Record<string, string> = {};
        for (const c of cRes.items ?? []) map[c.id] = c.name;
        setCampaignNames(map);
        setError(null);
      } catch (err) {
        setError(errMessage(err, "Failed to load assets"));
      }
    })();
  }, [ready, tenantId]);

  const filtered = useMemo(() => {
    return items.filter((a) => {
      if (status !== "all" && a.status !== status) return false;
      if (assetType !== "all" && a.asset_type !== assetType) return false;
      if (campaignId !== "all" && a.campaign_id !== campaignId) return false;
      if (search.trim() && !a.name.toLowerCase().includes(search.trim().toLowerCase()))
        return false;
      return true;
    });
  }, [items, status, assetType, campaignId, search]);

  const types = useMemo(
    () => Array.from(new Set(items.map((a) => a.asset_type))).sort(),
    [items],
  );

  return (
    <div className="space-y-4 p-5">
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setMode("all")}
          className={`rounded-[6px] px-3 py-1.5 text-sm ${
            mode === "all" ? "bg-bg-muted font-semibold" : "text-text-muted"
          }`}
        >
          All assets
        </button>
        <button
          type="button"
          onClick={() => setMode("single")}
          className={`rounded-[6px] px-3 py-1.5 text-sm ${
            mode === "single" ? "bg-bg-muted font-semibold" : "text-text-muted"
          }`}
        >
          Single asset type{" "}
          <span className="ml-1 rounded-full bg-[#e8def8] px-1.5 text-[10px] text-[#5b3d8a]">
            Beta
          </span>
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="h-8 rounded-[6px] border border-line px-2 text-sm"
        >
          <option value="all">All statuses</option>
          <option value="draft">Draft</option>
          <option value="published">Published</option>
        </select>
        <select
          value={assetType}
          onChange={(e) => setAssetType(e.target.value)}
          className="h-8 rounded-[6px] border border-line px-2 text-sm"
        >
          <option value="all">All asset types</option>
          {types.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <select
          value={campaignId}
          onChange={(e) => setCampaignId(e.target.value)}
          className="h-8 rounded-[6px] border border-line px-2 text-sm"
        >
          <option value="all">All campaigns</option>
          {Object.entries(campaignNames).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
        <select className="h-8 rounded-[6px] border border-line px-2 text-sm">
          <option>All owners</option>
        </select>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search assets"
          className="h-8 rounded-[6px] border border-line px-2 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-[10px] border border-line">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line bg-bg-muted/50 text-xs text-text-muted">
            <tr>
              <th className="px-3 py-2">Name</th>
              <th className="px-3 py-2">Asset Type</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Owner</th>
              <th className="px-3 py-2">Campaign</th>
              <th className="px-3 py-2">Performance</th>
              <th className="px-3 py-2">Updated</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((a) => (
              <tr key={a.id} className="border-b border-line">
                <td className="px-3 py-2 font-medium">{a.name}</td>
                <td className="px-3 py-2 capitalize">{a.asset_type}</td>
                <td className="px-3 py-2 capitalize">{a.status}</td>
                <td className="px-3 py-2 text-text-soft">—</td>
                <td className="px-3 py-2">
                  {a.campaign_id ? (
                    <Link
                      href={`/app/marketing/campaigns/${a.campaign_id}?view=canvas`}
                      className="text-info hover:underline"
                    >
                      {campaignNames[a.campaign_id] || "Campaign"}
                    </Link>
                  ) : (
                    <span className="text-text-soft">Add campaign</span>
                  )}
                </td>
                <td className="px-3 py-2 text-text-soft">0</td>
                <td className="px-3 py-2 text-xs text-text-soft">
                  {a.updated_at
                    ? new Date(a.updated_at).toLocaleString()
                    : "—"}
                </td>
              </tr>
            ))}
            {!filtered.length ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-sm text-text-soft">
                  {mode === "single"
                    ? "Pick filters to focus on a single asset type."
                    : "No assets yet. Add assets from a campaign canvas."}
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
