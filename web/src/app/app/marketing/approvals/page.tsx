"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api/client";
import {
  listMarketingApprovals,
  type CampaignApprovalItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const SCOPES = [
  { id: "all", label: "All" },
  { id: "pending", label: "Pending" },
  { id: "assigned", label: "Assigned" },
  { id: "requested", label: "Requested" },
] as const;

export default function MarketingApprovalsPage() {
  const { ready, tenantId } = useAuth();
  const [scope, setScope] = useState<(typeof SCOPES)[number]["id"]>("all");
  const [items, setItems] = useState<CampaignApprovalItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void (async () => {
      try {
        const res = await listMarketingApprovals(scope === "all" ? undefined : scope);
        setItems(res.items ?? []);
        setError(null);
      } catch (err) {
        setError(errMessage(err, "Failed to load approvals"));
      }
    })();
  }, [ready, tenantId, scope]);

  return (
    <div className="space-y-4 p-5">
      <div>
        <h2 className="text-base font-semibold">Approvals</h2>
        <p className="mt-1 text-sm text-text-muted">
          BizVoice scaffold — not present as a top tab in live HubSpot Marketing
          Studio Beta. Use for publishable asset review.
        </p>
      </div>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {SCOPES.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => setScope(s.id)}
            className={`rounded-[6px] px-3 py-1.5 text-sm ${
              scope === s.id ? "bg-bg-muted font-semibold" : "text-text-muted"
            }`}
          >
            {s.label}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto rounded-[10px] border border-line">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line bg-bg-muted/50 text-xs text-text-muted">
            <tr>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Campaign</th>
              <th className="px-3 py-2">Asset</th>
              <th className="px-3 py-2">Notes</th>
              <th className="px-3 py-2">Created</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id} className="border-b border-line">
                <td className="px-3 py-2 capitalize">{a.status}</td>
                <td className="px-3 py-2">
                  {a.campaign_id ? (
                    <Link
                      href={`/app/marketing/campaigns/${a.campaign_id}?view=canvas`}
                      className="text-info"
                    >
                      Open
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-3 py-2 text-text-soft">{a.asset_id || "—"}</td>
                <td className="px-3 py-2 text-text-muted">{a.notes || "—"}</td>
                <td className="px-3 py-2 text-xs text-text-soft">
                  {a.created_at ? new Date(a.created_at).toLocaleString() : "—"}
                </td>
              </tr>
            ))}
            {!items.length ? (
              <tr>
                <td colSpan={5} className="px-4 py-10 text-center text-sm text-text-soft">
                  No approvals in this filter.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      <Link href="/app/marketing/manage" className="text-sm text-info">
        ← Back to Manage
      </Link>
    </div>
  );
}
