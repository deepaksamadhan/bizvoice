"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createWebchatWidget,
  deleteWebchatWidget,
  embedSnippet,
  listWebchatWidgets,
  rotateWebchatWidgetKey,
  type WebchatWidget,
} from "@/lib/api/webchat";
import { useAuth } from "@/lib/auth/AuthProvider";
import { resolveApiBaseUrl } from "@/lib/env";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function WebchatPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<WebchatWidget[]>([]);
  const [name, setName] = useState("");
  const [greeting, setGreeting] = useState("Hi — how can we help?");
  const [origins, setOrigins] = useState("");
  const [rawKey, setRawKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const resolved = resolveApiBaseUrl();
  const apiBase = resolved.ok ? resolved.baseUrl : "http://127.0.0.1:8000";

  const load = useCallback(async () => {
    try {
      const body = await listWebchatWidgets();
      setItems(body.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load widgets"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onCreate() {
    if (!name.trim()) return;
    setBusy(true);
    try {
      const created = await createWebchatWidget({
        name: name.trim(),
        greeting: greeting.trim() || undefined,
        allowed_origins: origins
          .split(",")
          .map((o) => o.trim())
          .filter(Boolean),
      });
      setName("");
      setRawKey(created.widget_key ?? null);
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Website Chat"
        description="Embeddable widgets that dual-write into the Unified Inbox (M12)."
      />
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {rawKey ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          <p className="font-bold">Widget key (shown once)</p>
          <code className="mt-1 block break-all text-xs">{rawKey}</code>
          <pre className="mt-3 overflow-x-auto rounded-xl bg-white/80 p-3 text-[11px]">
            {embedSnippet(apiBase, rawKey)}
          </pre>
        </div>
      ) : null}

      <div className="card grid gap-3 p-5 md:grid-cols-2">
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Widget name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Greeting"
          value={greeting}
          onChange={(e) => setGreeting(e.target.value)}
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm md:col-span-2"
          placeholder="Allowed origins (comma-separated), empty = any"
          value={origins}
          onChange={(e) => setOrigins(e.target.value)}
        />
        <button
          type="button"
          disabled={busy || !name.trim()}
          onClick={() => void onCreate()}
          className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50 md:col-span-2"
        >
          Create widget
        </button>
      </div>

      <div className="space-y-3">
        {items.map((w) => (
          <section key={w.id} className="card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-text">{w.name}</h2>
                <p className="text-xs text-text-muted">
                  Prefix <code>{w.key_prefix}</code>
                </p>
              </div>
              <StatusPill tone={w.enabled ? "success" : "muted"}>
                {w.enabled ? "enabled" : "disabled"}
              </StatusPill>
            </div>
            {w.greeting ? (
              <p className="mt-2 text-sm text-text-muted">{w.greeting}</p>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded-xl border border-line px-3 py-1.5 text-xs font-bold"
                onClick={() =>
                  void rotateWebchatWidgetKey(w.id)
                    .then((body) => {
                      setRawKey(body.widget_key ?? null);
                      return load();
                    })
                    .catch((err) =>
                      setError(errMessage(err, "Rotate failed")),
                    )
                }
              >
                Rotate key
              </button>
              <button
                type="button"
                className="rounded-xl px-3 py-1.5 text-xs font-bold text-rose-600"
                onClick={() =>
                  void deleteWebchatWidget(w.id)
                    .then(load)
                    .catch((err) =>
                      setError(errMessage(err, "Delete failed")),
                    )
                }
              >
                Delete
              </button>
            </div>
          </section>
        ))}
        {!items.length ? (
          <p className="text-sm text-text-muted">No widgets yet.</p>
        ) : null}
      </div>
    </div>
  );
}
