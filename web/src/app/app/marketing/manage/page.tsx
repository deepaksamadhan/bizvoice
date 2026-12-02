"use client";

import { useState } from "react";
import Link from "next/link";

export default function MarketingManagePage() {
  const [tab, setTab] = useState<"tasks" | "activity">("tasks");

  return (
    <div className="space-y-4 p-5">
      <div className="flex gap-2 border-b border-line pb-2">
        <button
          type="button"
          onClick={() => setTab("tasks")}
          className={`rounded-[6px] px-3 py-1.5 text-sm ${
            tab === "tasks" ? "bg-bg-muted font-semibold" : "text-text-muted"
          }`}
        >
          Tasks
        </button>
        <button
          type="button"
          onClick={() => setTab("activity")}
          className={`rounded-[6px] px-3 py-1.5 text-sm ${
            tab === "activity" ? "bg-bg-muted font-semibold" : "text-text-muted"
          }`}
        >
          Activity feed
        </button>
      </div>

      {tab === "tasks" ? (
        <div className="rounded-[10px] border border-line px-4 py-12 text-center">
          <h3 className="text-sm font-semibold">No tasks yet.</h3>
          <p className="mt-1 text-sm text-text-muted">
            Create a task for yourself or assign one to a teammate.
          </p>
          <Link
            href="/app/tasks"
            className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
          >
            Create task
          </Link>
        </div>
      ) : (
        <div className="rounded-[10px] border border-line px-4 py-12 text-center">
          <h3 className="text-sm font-semibold">No activity yet.</h3>
          <p className="mt-1 text-sm text-text-muted">
            Campaign creates, asset publishes, and approvals will appear here.
          </p>
        </div>
      )}

      <p className="text-xs text-text-soft">
        HubSpot Marketing Studio &quot;Manage&quot; is Tasks + Activity — not the
        campaigns table. Campaigns live under{" "}
        <Link href="/app/marketing/campaigns" className="text-info">
          Overview / Campaigns table
        </Link>
        . Approvals scaffold:{" "}
        <Link href="/app/marketing/approvals" className="text-info">
          /app/marketing/approvals
        </Link>
        .
      </p>
    </div>
  );
}
