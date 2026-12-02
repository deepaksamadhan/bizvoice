"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { ApiError } from "@/lib/api/client";
import {
  getStudioOverview,
  listCampaigns,
  type CampaignItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";
import { CAMPAIGNS_TABLE_HREF } from "./tabs";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketingOverviewPage() {
  const { ready, tenantId } = useAuth();
  const [campaigns, setCampaigns] = useState<CampaignItem[]>([]);
  const [insights, setInsights] = useState<
    Array<{ id: string; title: string; body: string | null; severity: string }>
  >([]);
  const [pipelineMsg, setPipelineMsg] = useState(
    "Publish campaign assets to start seeing data.",
  );
  const [stats, setStats] = useState({ total: 0, live: 0, draft: 0 });
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      try {
        const ov = await getStudioOverview();
        setStats(ov.stats);
        setInsights(ov.insights ?? []);
        setCampaigns(ov.campaigns ?? []);
        setPipelineMsg(
          ov.pipeline?.message ||
            "Publish campaign assets to start seeing data.",
        );
      } catch {
        const res = await listCampaigns();
        const items = res.items ?? [];
        setCampaigns(items.slice(0, 10));
        setStats({
          total: items.length,
          live: items.filter((c) =>
            ["running", "active", "live"].includes((c.status || "").toLowerCase()),
          ).length,
          draft: items.filter((c) =>
            ["draft", "planned", "paused"].includes((c.status || "").toLowerCase()),
          ).length,
        });
      }
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load overview"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  return (
    <div className="space-y-5 p-5">
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <section className="rounded-[10px] border border-line p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-text">
            <Sparkles className="h-4 w-4" />
            AI Insights
          </h2>
          <span className="rounded-full bg-[#e8def8] px-2 py-0.5 text-[11px] font-medium text-[#5b3d8a]">
            LIVE
          </span>
        </div>
        {insights.length === 0 ? (
          <div className="rounded-[8px] bg-bg-muted/60 px-4 py-8 text-center">
            <h3 className="text-base font-semibold text-text">
              Stay ahead of what needs attention.
            </h3>
            <p className="mt-2 text-sm text-text-muted">
              We&apos;ll monitor your campaigns and surface performance changes,
              opportunities, and recommended actions here.
            </p>
          </div>
        ) : (
          <ul className="space-y-2">
            {insights.map((i) => (
              <li key={i.id} className="rounded-[8px] border border-line px-3 py-2">
                <p className="text-sm font-medium">{i.title}</p>
                {i.body ? <p className="text-xs text-text-muted">{i.body}</p> : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-[10px] border border-line p-5">
        <h2 className="text-sm font-semibold text-text">Campaign pipeline</h2>
        <p className="mt-2 text-sm text-text-muted">{pipelineMsg}</p>
        <p className="mt-1 text-xs text-text-soft">
          Contacts, opens, clicks, and pipeline influence appear once your first
          asset goes live.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-[8px] border border-line px-3 py-2">
            <p className="text-xs text-text-soft">Campaigns</p>
            <p className="text-xl font-semibold">{stats.total}</p>
          </div>
          <div className="rounded-[8px] border border-line px-3 py-2">
            <p className="text-xs text-text-soft">Live / running</p>
            <p className="text-xl font-semibold">{stats.live}</p>
          </div>
          <div className="rounded-[8px] border border-line px-3 py-2">
            <p className="text-xs text-text-soft">Draft / planned</p>
            <p className="text-xl font-semibold">{stats.draft}</p>
          </div>
        </div>
      </section>

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-text">
            Campaigns{" "}
            <span className="text-sm font-normal text-text-soft">
              {stats.total} campaign{stats.total === 1 ? "" : "s"}
            </span>
          </h2>
          <Link
            href={CAMPAIGNS_TABLE_HREF}
            className="text-sm font-medium text-info hover:underline"
          >
            Open manage table
          </Link>
        </div>
        <ul className="divide-y divide-line rounded-[10px] border border-line">
          {campaigns.map((c) => (
            <li
              key={c.id}
              className="flex items-center justify-between gap-3 px-4 py-3"
            >
              <div>
                <Link
                  href={`/app/marketing/campaigns/${c.id}?view=canvas`}
                  className="text-sm font-medium text-text hover:underline"
                >
                  {c.name}
                </Link>
                <p className="text-xs text-text-soft">
                  {c.channel} · {c.status}
                </p>
              </div>
              <Link
                href={`/app/marketing/analyze`}
                className="text-xs font-medium text-info"
              >
                Analyze
              </Link>
            </li>
          ))}
          {!campaigns.length ? (
            <li className="px-4 py-10 text-center">
              <h3 className="text-sm font-semibold">Your next campaign starts here.</h3>
              <p className="mt-1 text-sm text-text-muted">
                Campaigns connect your assets, data, and insights — so you can see
                what works and do more of it.
              </p>
              <Link
                href={CAMPAIGNS_TABLE_HREF}
                className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
              >
                Create campaign
              </Link>
            </li>
          ) : null}
        </ul>
      </section>
    </div>
  );
}
