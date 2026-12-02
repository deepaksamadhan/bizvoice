"use client";

import { useEffect, useMemo, useState } from "react";
import { SimpleMonthCalendar } from "@/components/marketing/SimpleMonthCalendar";
import { ApiError } from "@/lib/api/client";
import { listCampaigns, listMarketingAssets } from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function MarketingCalendarPage() {
  const { ready, tenantId } = useAuth();
  const [events, setEvents] = useState<
    Array<{ id: string; title: string; start: string }>
  >([]);
  const [error, setError] = useState<string | null>(null);
  const [viewTab, setViewTab] = useState("all");

  useEffect(() => {
    if (!ready || !tenantId) return;
    void (async () => {
      try {
        const [cRes, aRes] = await Promise.all([
          listCampaigns(),
          listMarketingAssets().catch(() => ({ items: [] })),
        ]);
        const next: Array<{ id: string; title: string; start: string }> = [];
        for (const c of cRes.items ?? []) {
          if (c.start_at)
            next.push({ id: `cs-${c.id}`, title: c.name, start: c.start_at });
          if (c.end_at)
            next.push({
              id: `ce-${c.id}`,
              title: `${c.name} (end)`,
              start: c.end_at,
            });
        }
        for (const a of aRes.items ?? []) {
          if (a.due_at)
            next.push({ id: `ad-${a.id}`, title: `Due: ${a.name}`, start: a.due_at });
          if (a.publish_at)
            next.push({
              id: `ap-${a.id}`,
              title: `Publish: ${a.name}`,
              start: a.publish_at,
            });
        }
        setEvents(next);
        setError(null);
      } catch (err) {
        setError(errMessage(err, "Failed to load calendar"));
      }
    })();
  }, [ready, tenantId]);

  const tabs = useMemo(
    () => [
      { id: "all", label: "All calendar events" },
      { id: "tasks", label: "Campaign tasks" },
      { id: "campaigns", label: "All campaigns" },
      { id: "email", label: "Marketing email" },
    ],
    [],
  );

  return (
    <div className="space-y-4 p-5">
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2 border-b border-line pb-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setViewTab(t.id)}
            className={`rounded-[6px] px-3 py-1.5 text-sm ${
              viewTab === t.id
                ? "bg-bg-muted font-semibold"
                : "text-text-muted"
            }`}
          >
            {t.label}
          </button>
        ))}
        <span className="ml-auto text-sm text-text-soft">
          Month · Week/Day via FullCalendar next
        </span>
      </div>
      <SimpleMonthCalendar events={events} />
    </div>
  );
}
