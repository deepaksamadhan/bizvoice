"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createWebhookEndpoint,
  deleteWebhookEndpoint,
  listMarketplace,
  listWebhookDeliveries,
  listWebhookEndpoints,
  pingWebhookEndpoint,
  type MarketplaceItem,
  type WebhookDelivery,
  type WebhookEndpoint,
} from "@/lib/api/developer";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function DevelopersPage() {
  const { ready, tenantId } = useAuth();
  const [endpoints, setEndpoints] = useState<WebhookEndpoint[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);
  const [catalog, setCatalog] = useState<MarketplaceItem[]>([]);
  const [url, setUrl] = useState("https://example.com/hooks/bizvoice");
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [eps, market] = await Promise.all([
        listWebhookEndpoints(),
        listMarketplace(),
      ]);
      const items = eps.items ?? [];
      setEndpoints(items);
      setCatalog(market.items ?? []);
      setSelectedId((prev) => {
        if (prev && items.some((e) => e.id === prev)) return prev;
        return items[0]?.id ?? null;
      });
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load developer tools"));
    }
  }, []);

  const loadDeliveries = useCallback(async (id: string | null) => {
    if (!id) {
      setDeliveries([]);
      return;
    }
    try {
      const body = await listWebhookDeliveries(id);
      setDeliveries(body.items ?? []);
    } catch {
      setDeliveries([]);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadDeliveries(selectedId);
  }, [ready, tenantId, selectedId, loadDeliveries]);

  async function onCreate() {
    if (!url.trim()) return;
    setBusy(true);
    try {
      const created = await createWebhookEndpoint({
        url: url.trim(),
        event_types: ["ticket.created", "conversation.handover", "ping"],
        secret: secret.trim() || undefined,
      });
      setSecret("");
      await load();
      setSelectedId(created.id);
      setNotice("Webhook endpoint created");
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Developers"
        description="Outbound webhooks, delivery logs, and marketplace catalog (M20)."
      />
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </p>
      ) : null}

      <div className="card grid gap-3 p-5 md:grid-cols-4">
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm md:col-span-2"
          placeholder="https://…"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Signing secret (optional)"
          value={secret}
          onChange={(e) => setSecret(e.target.value)}
        />
        <button
          type="button"
          disabled={busy || !url.trim()}
          onClick={() => void onCreate()}
          className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
        >
          Add webhook
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <section className="rounded-3xl border border-black/5 bg-white/80 p-3 shadow-sm">
          {endpoints.length === 0 ? (
            <p className="p-3 text-sm text-text-muted">No webhook endpoints.</p>
          ) : (
            <ul className="space-y-1">
              {endpoints.map((e) => (
                <li key={e.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(e.id)}
                    className={`w-full rounded-2xl px-3 py-2.5 text-left transition ${
                      e.id === selectedId
                        ? "bg-sky-50 ring-1 ring-sky-200"
                        : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="truncate text-sm font-bold">{e.url}</div>
                    <div className="mt-0.5 text-[11px] text-text-muted">
                      {(e.event_types || []).join(", ")}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          {!selectedId ? (
            <p className="text-sm text-text-muted">Select an endpoint.</p>
          ) : (
            <>
              <div className="mb-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void pingWebhookEndpoint(selectedId, true)
                      .then(() => loadDeliveries(selectedId))
                      .then(() => setNotice("Dry-run ping delivered"))
                      .catch((err) => setError(errMessage(err, "Ping failed")))
                  }
                  className="rounded-full bg-primary px-3 py-1.5 text-xs font-normal text-white disabled:opacity-50"
                >
                  Dry-run ping
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void deleteWebhookEndpoint(selectedId)
                      .then(load)
                      .catch((err) => setError(errMessage(err, "Delete failed")))
                  }
                  className="rounded-xl text-xs font-bold text-red-600"
                >
                  Delete
                </button>
              </div>
              <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-text-soft">
                Deliveries
              </h3>
              {deliveries.length === 0 ? (
                <p className="text-sm text-text-muted">No deliveries yet.</p>
              ) : (
                <ul className="mb-6 space-y-2">
                  {deliveries.map((d) => (
                    <li
                      key={d.id}
                      className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-sm"
                    >
                      <span>
                        {d.event_type} · {d.status}
                      </span>
                      <StatusPill
                        tone={d.status === "delivered" ? "success" : "warn"}
                      >
                        {d.response_status ?? d.status}
                      </StatusPill>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>

      <section className="card p-5">
        <h2 className="mb-3 text-sm font-bold">Marketplace catalog</h2>
        <ul className="space-y-2">
          {catalog.map((item) => (
            <li key={item.id} className="rounded-xl bg-slate-50 px-3 py-2 text-sm">
              <div className="font-bold">
                {item.name}{" "}
                <span className="text-[11px] font-normal text-text-muted">
                  ({item.kind})
                </span>
              </div>
              <div className="text-text-muted">{item.description}</div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
