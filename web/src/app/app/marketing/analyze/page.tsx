"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiError } from "@/lib/api/client";
import { getMarketingAnalyze } from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketingAnalyzePage() {
  const { ready, tenantId } = useAuth();
  const [data, setData] = useState<Awaited<
    ReturnType<typeof getMarketingAnalyze>
  > | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void (async () => {
      try {
        setData(await getMarketingAnalyze());
        setError(null);
      } catch (err) {
        setError(errMessage(err, "Failed to load analyze"));
      }
    })();
  }, [ready, tenantId]);

  const topline = data?.topline || {};
  const chart = (data?.asset_performance || []).map((r) => ({
    name: r.asset_type,
    count: r.count,
  }));

  return (
    <div className="space-y-5 p-5">
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-2 text-sm">
        <span className="rounded-[6px] border border-line px-3 py-1.5">
          Campaigns ({data?.campaigns?.length ?? 0})
        </span>
        <span className="rounded-[6px] border border-line px-3 py-1.5">
          Date range (This year)
        </span>
        <span className="rounded-[6px] border border-line px-3 py-1.5">
          Advanced filters
        </span>
      </div>

      <section className="rounded-[10px] border border-line p-4">
        <h2 className="text-sm font-semibold">Topline metrics</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          {[
            ["Contacts Influenced", topline.contacts_influenced ?? 0],
            ["Attributed revenue", `$${topline.attributed_revenue ?? 0}`],
            ["Total spend", `$${topline.total_spend ?? 0}`],
            ["Deals influenced", topline.deals_influenced ?? 0],
          ].map(([label, value]) => (
            <div key={String(label)} className="rounded-[8px] border border-line px-3 py-2">
              <p className="text-xs text-text-soft">{label}</p>
              <p className="text-xl font-semibold">{value}</p>
            </div>
          ))}
        </div>
        {data?.attribution_note ? (
          <p className="mt-3 text-xs text-text-muted">{data.attribution_note}</p>
        ) : null}
      </section>

      {[
        ["Generate & convert contacts", "How are contacts converting to opportunities?"],
        ["Build awareness", "How many people are we reaching and are they paying attention?"],
        ["Influence deals", "What opportunities are our campaigns moving forward?"],
        ["Return on spend", "How is marketing spend performing?"],
      ].map(([title, blurb]) => (
        <section key={title} className="rounded-[10px] border border-line p-4">
          <h2 className="text-sm font-semibold">{title}</h2>
          <p className="mt-1 text-sm text-text-muted">{blurb}</p>
          <p className="mt-3 rounded-[8px] bg-bg-muted/60 px-3 py-6 text-center text-sm text-text-soft">
            Honest empty state — publish assets and record campaign events to populate
            charts.
          </p>
        </section>
      ))}

      <section className="rounded-[10px] border border-line p-4">
        <h2 className="text-sm font-semibold">Asset performance</h2>
        {chart.length ? (
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chart}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="var(--primary, #0f6a5a)" radius={4} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="mt-3 text-sm text-text-soft">
            No assets yet. Create or associate your first asset to get started.
          </p>
        )}
      </section>
    </div>
  );
}
