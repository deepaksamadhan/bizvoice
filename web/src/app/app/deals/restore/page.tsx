"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  bulkDeals,
  listDeals,
  restoreDeal,
  type DealItem,
} from "@/lib/api/sales";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return "—";
  }
}

function formatMoney(amount: number | null, currency: string): string {
  if (amount == null) return "—";
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: currency || "USD",
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount}`;
  }
}

export default function RestoreDealsPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<DealItem[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await listDeals({
        deleted_only: true,
        sort: "updated",
        sort_dir: "desc",
        limit: 300,
      });
      setItems(res.items ?? []);
      setSelected(new Set());
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load deleted deals"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function restoreOne(id: string) {
    try {
      await restoreDeal(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Restore failed"));
    }
  }

  async function restoreSelected() {
    if (!selected.size) return;
    try {
      await bulkDeals({
        action: "restore",
        ids: Array.from(selected),
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Bulk restore failed"));
    }
  }

  return (
    <div className="space-y-4 pb-8">
      <Link
        href="/app/deals"
        className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to deals
      </Link>

      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <Panel className="overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="display text-[20px] font-medium tracking-tight text-text">
              Restore deals
            </h1>
            <p className="mt-1 text-sm text-text-muted">
              Soft-deleted deals you can bring back to the pipeline.
            </p>
          </div>
          <Button
            disabled={!selected.size}
            onClick={() => void restoreSelected()}
          >
            Restore selected
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead>
              <tr className="text-text-muted">
                <th className="w-10 px-5 py-3">
                  <input
                    type="checkbox"
                    checked={
                      items.length > 0 && selected.size === items.length
                    }
                    onChange={() => {
                      if (selected.size === items.length) setSelected(new Set());
                      else setSelected(new Set(items.map((d) => d.id)));
                    }}
                    aria-label="Select all"
                  />
                </th>
                <th className="px-5 py-3 font-normal">Deal name</th>
                <th className="px-5 py-3 font-normal">Amount</th>
                <th className="px-5 py-3 font-normal">Deleted at</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-5 py-10 text-center text-text-soft"
                  >
                    No deleted deals.
                  </td>
                </tr>
              ) : (
                items.map((d) => (
                  <tr key={d.id} className="border-t border-line">
                    <td className="px-5 py-3">
                      <input
                        type="checkbox"
                        checked={selected.has(d.id)}
                        onChange={() => {
                          setSelected((prev) => {
                            const next = new Set(prev);
                            if (next.has(d.id)) next.delete(d.id);
                            else next.add(d.id);
                            return next;
                          });
                        }}
                        aria-label={`Select ${d.name}`}
                      />
                    </td>
                    <td className="px-5 py-3 font-medium">{d.name}</td>
                    <td className="px-5 py-3 text-text-muted">
                      {formatMoney(d.amount, d.currency)}
                    </td>
                    <td className="px-5 py-3 text-text-muted">
                      {formatWhen(d.soft_deleted_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        variant="secondary"
                        className="h-8 text-xs"
                        onClick={() => void restoreOne(d.id)}
                      >
                        Restore
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
