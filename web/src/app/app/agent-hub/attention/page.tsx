"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { listAttention, patchAttention, type AttentionItem } from "@/lib/api/agentHub";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type AttentionFilter =
  | "all"
  | "approvals"
  | "issues"
  | "high"
  | "medium"
  | "resolved";

function severityTone(sev: string) {
  if (sev === "high" || sev === "critical") return "warn" as const;
  if (sev === "medium") return "info" as const;
  return "muted" as const;
}

export default function AgentHubAttentionPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<AttentionItem[]>([]);
  const [counts, setCounts] = useState({
    approvals: 0,
    issues: 0,
    high: 0,
    medium: 0,
    resolved: 0,
  });
  const [filter, setFilter] = useState<AttentionFilter>("all");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const params: Parameters<typeof listAttention>[0] = { sync: true };
    if (filter === "approvals") params.kind = "approvals";
    else if (filter === "issues") params.kind = "issues";
    else if (filter === "high") params.severity = "high";
    else if (filter === "medium") params.severity = "medium";
    else if (filter === "resolved") params.status = "resolved";

    try {
      const res = await listAttention(params);
      setItems(res.items ?? []);
      if (res.counts) setCounts(res.counts);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load attention queue"));
    }
  }, [filter]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onPatch(id: string, status: string) {
    setBusyId(id);
    try {
      await patchAttention(id, { status });
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not update item"));
    } finally {
      setBusyId(null);
    }
  }

  const chips: { id: AttentionFilter; label: string; count: number }[] = [
    { id: "approvals", label: "Approvals", count: counts.approvals },
    { id: "issues", label: "Issues", count: counts.issues },
    { id: "high", label: "High severity", count: counts.high },
    { id: "medium", label: "Medium severity", count: counts.medium },
    { id: "resolved", label: "Resolved", count: counts.resolved },
  ];

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/agent-hub/inbox"
            className="inline-flex h-9 items-center rounded-[6px] border border-line-strong bg-white px-3.5 text-sm"
          >
            Agent Inbox
          </Link>
          <AgentHubCreateMenu />
        </>
      }
    >
      <div className="p-5 md:p-6">
        <p className="mb-4 text-sm text-text-muted">
          Agent and workflow signals that need a human decision — approvals, failures, and data
          issues.
        </p>

        <div className="mb-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setFilter("all")}
            className={`rounded-full border px-3 py-1 text-xs font-medium ${
              filter === "all"
                ? "border-primary bg-primary/10 text-text"
                : "border-line text-text-muted hover:bg-bg-muted"
            }`}
          >
            All
          </button>
          {chips.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => setFilter(c.id)}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                filter === c.id
                  ? "border-primary bg-primary/10 text-text"
                  : "border-line text-text-muted hover:bg-bg-muted"
              }`}
            >
              {c.label}
              <span className="ml-1.5 tabular-nums text-text-soft">{c.count}</span>
            </button>
          ))}
        </div>

        {error ? (
          <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <ul className="divide-y divide-line rounded-[10px] border border-line">
          {items.map((item) => (
            <li key={item.id} className="px-4 py-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  {item.href ? (
                    <Link href={item.href} className="group block">
                      <p className="text-sm font-semibold text-info group-hover:underline">
                        {item.title}
                      </p>
                    </Link>
                  ) : (
                    <p className="text-sm font-semibold text-text">{item.title}</p>
                  )}
                  {item.description ? (
                    <p className="mt-0.5 text-xs text-text-muted">{item.description}</p>
                  ) : null}
                  {item.recommended_action ? (
                    <p className="mt-1 text-xs text-text-soft">{item.recommended_action}</p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <StatusPill tone="muted">{item.kind.replaceAll("_", " ")}</StatusPill>
                    <StatusPill tone={severityTone(item.severity)}>{item.severity}</StatusPill>
                    <StatusPill tone={item.status === "resolved" ? "success" : "info"}>
                      {item.status}
                    </StatusPill>
                  </div>
                </div>
                {item.status !== "resolved" && item.status !== "dismissed" ? (
                  <div className="flex shrink-0 flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => void onPatch(item.id, "resolved")}
                      className="h-8 rounded-[6px] border border-line px-2.5 text-xs font-semibold hover:bg-bg-muted disabled:opacity-50"
                    >
                      Resolve
                    </button>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => void onPatch(item.id, "dismissed")}
                      className="h-8 rounded-[6px] border border-line px-2.5 text-xs font-semibold hover:bg-bg-muted disabled:opacity-50"
                    >
                      Dismiss
                    </button>
                  </div>
                ) : null}
              </div>
            </li>
          ))}
          {!items.length ? (
            <li className="px-4 py-12 text-center">
              <p className="text-sm font-medium text-text">You&apos;re all caught up</p>
              <p className="mt-1 text-xs text-text-soft">
                {filter === "all"
                  ? "Nothing needs attention right now."
                  : "No items match this filter."}
              </p>
            </li>
          ) : null}
        </ul>
      </div>
    </HubShell>
  );
}