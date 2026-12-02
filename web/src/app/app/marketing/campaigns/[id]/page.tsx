"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import type { Edge, Node } from "@xyflow/react";
import { ArrowLeft, FileText } from "lucide-react";
import { CampaignCanvas } from "@/components/marketing/CampaignCanvas";
import { SimpleMonthCalendar } from "@/components/marketing/SimpleMonthCalendar";
import { ApiError } from "@/lib/api/client";
import {
  createMarketingAsset,
  getCampaign,
  listMarketingAssets,
  updateCampaignBrief,
  updateCampaignCanvas,
  updateMarketingAsset,
  type CampaignAssetItem,
  type CampaignItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

type View = "canvas" | "calendar" | "board" | "table";
const STAGES = ["idea", "in_progress", "review", "ready", "published"] as const;

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function CampaignWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const view = (search.get("view") as View) || "canvas";
  const [campaign, setCampaign] = useState<CampaignItem | null>(null);
  const [assets, setAssets] = useState<CampaignAssetItem[]>([]);
  const [briefOpen, setBriefOpen] = useState(false);
  const [goal, setGoal] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const c = await getCampaign(id);
      setCampaign(c);
      setGoal(c.goal || "");
      setNotes(c.notes || "");
      const a = await listMarketingAssets({ campaign_id: id }).catch(() => ({
        items: [] as CampaignAssetItem[],
      }));
      setAssets(a.items ?? []);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load campaign"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const graph = useMemo(() => {
    const nodes = (campaign?.canvas_json?.nodes || []) as Node[];
    const edges = (campaign?.canvas_json?.edges || []) as Edge[];
    return { nodes, edges };
  }, [campaign]);

  function setView(v: View) {
    router.replace(`/app/marketing/campaigns/${id}?view=${v}`);
  }

  async function saveCanvas(payload: { nodes: Node[]; edges: Edge[] }) {
    if (!id) return;
    try {
      const c = await updateCampaignCanvas(id, payload);
      setCampaign(c);
      setNotice("Canvas saved");
    } catch (err) {
      setError(errMessage(err, "Could not save canvas"));
    }
  }

  async function onAddAsset(assetType: string, label: string) {
    if (!id) return;
    try {
      const a = await createMarketingAsset({
        name: label,
        asset_type: assetType,
        campaign_id: id,
        board_stage: "idea",
      });
      setAssets((prev) => [a, ...prev]);
    } catch {
      /* canvas node still local until save */
    }
  }

  async function saveBrief() {
    if (!id) return;
    try {
      const c = await updateCampaignBrief(id, { goal, notes });
      setCampaign(c);
      setNotice("Brief saved");
      setBriefOpen(false);
    } catch (err) {
      setError(errMessage(err, "Could not save brief"));
    }
  }

  async function moveStage(assetId: string, stage: string) {
    try {
      const updated = await updateMarketingAsset(assetId, { board_stage: stage });
      setAssets((prev) => prev.map((a) => (a.id === assetId ? updated : a)));
    } catch (err) {
      setError(errMessage(err, "Could not move card"));
    }
  }

  const calEvents = useMemo(() => {
    const events = [];
    if (campaign?.start_at) {
      events.push({
        id: `start-${campaign.id}`,
        title: `${campaign.name} start`,
        start: campaign.start_at,
      });
    }
    if (campaign?.end_at) {
      events.push({
        id: `end-${campaign.id}`,
        title: `${campaign.name} end`,
        start: campaign.end_at,
      });
    }
    for (const a of assets) {
      if (a.due_at)
        events.push({ id: `due-${a.id}`, title: `Due: ${a.name}`, start: a.due_at });
      if (a.publish_at)
        events.push({
          id: `pub-${a.id}`,
          title: `Publish: ${a.name}`,
          start: a.publish_at,
        });
    }
    return events;
  }, [campaign, assets]);

  return (
    <div className="space-y-4 pb-8">
      <div className="flex flex-wrap items-center gap-3 rounded-[10px] border border-line bg-white px-4 py-3">
        <Link
          href="/app/marketing/campaigns"
          className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
        >
          <ArrowLeft className="h-4 w-4" />
          Campaigns
        </Link>
        <span className="text-text-soft">/</span>
        <h1 className="text-sm font-semibold text-text">
          {campaign?.name || "Campaign"}
        </h1>
        <span className="rounded-full border border-line px-2 py-0.5 text-[11px] capitalize text-text-muted">
          {campaign?.status || "draft"}
        </span>
        <div className="ml-auto flex flex-wrap items-center gap-1 rounded-[8px] border border-line p-0.5">
          {(["canvas", "calendar", "board", "table"] as View[]).map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => setView(v)}
              className={`rounded-[6px] px-3 py-1.5 text-xs capitalize ${
                view === v ? "bg-bg-muted font-semibold" : "text-text-muted"
              }`}
            >
              {v}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setBriefOpen(true)}
          className="inline-flex h-8 items-center gap-1 rounded-[6px] border border-line px-3 text-xs"
        >
          <FileText className="h-3.5 w-3.5" />
          Campaign Brief
        </button>
        <Link
          href="/app/campaigns"
          className="inline-flex h-8 items-center rounded-[6px] border border-line px-3 text-xs"
        >
          WhatsApp run
        </Link>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-[6px] border border-line bg-bg-muted px-3 py-2 text-sm text-text-muted">
          {notice}
        </p>
      ) : null}

      {view === "canvas" ? (
        <CampaignCanvas
          initialNodes={graph.nodes}
          initialEdges={graph.edges}
          onSave={(g) => void saveCanvas(g)}
          onAddAsset={(t, l) => void onAddAsset(t, l)}
        />
      ) : null}

      {view === "calendar" ? <SimpleMonthCalendar events={calEvents} /> : null}

      {view === "board" ? (
        <div className="grid gap-3 overflow-x-auto md:grid-cols-5">
          {STAGES.map((stage) => {
            const cards = assets.filter((a) => (a.board_stage || "idea") === stage);
            return (
              <div
                key={stage}
                className="min-h-[240px] rounded-[10px] border border-line bg-bg-muted/40 p-2"
              >
                <p className="mb-2 px-1 text-xs font-semibold uppercase tracking-wide text-text-muted">
                  {stage.replace("_", " ")}
                </p>
                <div className="space-y-2">
                  {cards.map((a) => (
                    <div
                      key={a.id}
                      className="rounded-[8px] border border-line bg-white px-3 py-2 shadow-sm"
                    >
                      <p className="text-sm font-medium">{a.name}</p>
                      <p className="text-[11px] capitalize text-text-soft">
                        {a.asset_type} · {a.status}
                      </p>
                      <select
                        value={a.board_stage || "idea"}
                        onChange={(e) => void moveStage(a.id, e.target.value)}
                        className="mt-2 h-7 w-full rounded-[4px] border border-line text-xs"
                      >
                        {STAGES.map((s) => (
                          <option key={s} value={s}>
                            {s.replace("_", " ")}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                  {!cards.length ? (
                    <p className="px-1 text-[11px] text-text-soft">No cards</p>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      ) : null}

      {view === "table" ? (
        <div className="overflow-x-auto rounded-[10px] border border-line">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line bg-bg-muted/50 text-xs text-text-muted">
              <tr>
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Stage</th>
                <th className="px-3 py-2">Due</th>
                <th className="px-3 py-2">Publish</th>
              </tr>
            </thead>
            <tbody>
              {assets.map((a) => (
                <tr key={a.id} className="border-b border-line">
                  <td className="px-3 py-2 font-medium">{a.name}</td>
                  <td className="px-3 py-2 capitalize">{a.asset_type}</td>
                  <td className="px-3 py-2 capitalize">{a.status}</td>
                  <td className="px-3 py-2">{a.board_stage || "idea"}</td>
                  <td className="px-3 py-2 text-xs text-text-soft">
                    {a.due_at ? new Date(a.due_at).toLocaleDateString() : "—"}
                  </td>
                  <td className="px-3 py-2 text-xs text-text-soft">
                    {a.publish_at
                      ? new Date(a.publish_at).toLocaleDateString()
                      : "—"}
                  </td>
                </tr>
              ))}
              {!assets.length ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-sm text-text-soft">
                    No assets yet. Add some from the canvas.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      ) : null}

      {briefOpen ? (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
          <div className="h-full w-full max-w-md overflow-y-auto bg-white p-5 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Campaign Brief</h2>
              <button type="button" onClick={() => setBriefOpen(false)} className="text-sm">
                Close
              </button>
            </div>
            <p className="mb-4 text-xs text-text-muted">
              Organize knowledge for your team and tailor how AI responds.
            </p>
            <label className="mb-3 block text-sm font-medium">
              Goal / Primary goal
              <textarea
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                rows={3}
                className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
              />
            </label>
            <label className="mb-3 block text-sm font-medium">
              Notes
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={4}
                className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
              />
            </label>
            <Link
              href={`/app/marketing/campaigns/${id}/brief`}
              className="mb-4 inline-block text-sm text-info"
            >
              Open full brief
            </Link>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setBriefOpen(false)}
                className="h-9 rounded-[6px] border border-line px-3 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void saveBrief()}
                className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
              >
                Save changes
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
