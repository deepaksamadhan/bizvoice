"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  listToolInvocations,
  listTools,
  updateTool,
  type ToolInvocation,
  type ToolItem,
} from "@/lib/api/tools";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function ToolsPage() {
  const { ready, tenantId } = useAuth();
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [invocations, setInvocations] = useState<ToolInvocation[]>([]);
  const [filterName, setFilterName] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [toolsBody, invBody] = await Promise.all([
        listTools(false),
        listToolInvocations(40, filterName || undefined),
      ]);
      setTools(toolsBody.items ?? []);
      setInvocations(invBody.items ?? []);
    } catch (err) {
      setTools([]);
      setInvocations([]);
      setError(errMessage(err, "Failed to load tools"));
    } finally {
      setLoading(false);
    }
  }, [filterName]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onToggle(tool: ToolItem) {
    setBusy(true);
    setError(null);
    try {
      await updateTool(tool.name, { is_active: !tool.is_active });
      await load();
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tools"
        description="Global tool registry, activation, and tenant invocation history (M6)."
      />

      {error ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            Registry
          </h2>
          <StatusPill tone={loading ? "info" : "success"}>
            {loading ? "Loading" : `${tools.length} tools`}
          </StatusPill>
        </div>
        {tools.length === 0 && !loading ? (
          <p className="text-sm text-text-muted">No tools in registry.</p>
        ) : (
          <ul className="space-y-2">
            {tools.map((t) => (
              <li
                key={t.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-black/5 bg-white px-3 py-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-text">
                      {t.display_name || t.name}
                    </span>
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-text-muted">
                      {t.name}
                    </code>
                    {t.is_system ? (
                      <StatusPill tone="muted">system</StatusPill>
                    ) : null}
                    <StatusPill tone={t.handler_registered ? "success" : "warn"}>
                      {t.handler_registered ? "handler ok" : "no handler"}
                    </StatusPill>
                    <StatusPill tone="muted">{t.risk_level || "low"}</StatusPill>
                  </div>
                  {t.description ? (
                    <p className="mt-1 text-xs text-text-muted">{t.description}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onToggle(t)}
                  className={`rounded-xl px-3 py-2 text-xs font-bold disabled:opacity-50 ${
                    t.is_active
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-slate-200 text-slate-700"
                  }`}
                >
                  {t.is_active ? "Active — click to disable" : "Inactive — click to enable"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            Invocations
          </h2>
          <select
            className="h-9 rounded-xl border border-black/10 bg-white px-3 text-sm"
            value={filterName}
            onChange={(e) => setFilterName(e.target.value)}
          >
            <option value="">All tools</option>
            {tools.map((t) => (
              <option key={t.name} value={t.name}>
                {t.name}
              </option>
            ))}
          </select>
        </div>
        {invocations.length === 0 ? (
          <p className="text-sm text-text-muted">No invocations yet for this tenant.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead>
                <tr className="border-b border-black/5 text-xs uppercase tracking-wide text-text-soft">
                  <th className="py-2 pr-3 font-bold">When</th>
                  <th className="py-2 pr-3 font-bold">Tool</th>
                  <th className="py-2 pr-3 font-bold">Status</th>
                  <th className="py-2 pr-3 font-bold">ms</th>
                  <th className="py-2 font-bold">Detail</th>
                </tr>
              </thead>
              <tbody>
                {invocations.map((row) => (
                  <tr key={row.id} className="border-b border-black/5 align-top">
                    <td className="py-2 pr-3 text-xs text-text-muted">
                      {row.created_at
                        ? new Date(row.created_at).toLocaleString()
                        : "—"}
                    </td>
                    <td className="py-2 pr-3 font-semibold">{row.tool_name}</td>
                    <td className="py-2 pr-3">
                      <StatusPill
                        tone={
                          row.status === "ok" || row.status === "success"
                            ? "success"
                            : row.status === "error" || row.status === "denied"
                              ? "warn"
                              : "muted"
                        }
                      >
                        {row.status}
                      </StatusPill>
                    </td>
                    <td className="py-2 pr-3">{row.duration_ms ?? "—"}</td>
                    <td className="py-2 text-xs text-text-muted">
                      {row.error ||
                        row.result_summary ||
                        row.arguments_summary ||
                        "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
