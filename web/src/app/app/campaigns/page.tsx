"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  addCampaignRecipients,
  cancelCampaign,
  createCampaign,
  deleteCampaign,
  listCampaignRecipients,
  listCampaigns,
  runCampaign,
  type CampaignItem,
  type CampaignRecipient,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function CampaignsPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<CampaignItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [recipients, setRecipients] = useState<CampaignRecipient[]>([]);
  const [name, setName] = useState("");
  const [template, setTemplate] = useState("");
  const [phones, setPhones] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const body = await listCampaigns();
      const list = body.items ?? [];
      setItems(list);
      setSelectedId((prev) => {
        if (prev && list.some((c) => c.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load campaigns"));
    }
  }, []);

  const loadRecipients = useCallback(async (id: string | null) => {
    if (!id) {
      setRecipients([]);
      return;
    }
    try {
      const body = await listCampaignRecipients(id);
      setRecipients(body.items ?? []);
    } catch (err) {
      setRecipients([]);
      setError(errMessage(err, "Failed to load recipients"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadRecipients(selectedId);
  }, [ready, tenantId, selectedId, loadRecipients]);

  const selected = items.find((c) => c.id === selectedId) ?? null;

  async function onCreate() {
    if (!name.trim()) return;
    setBusy(true);
    try {
      const created = await createCampaign({
        name: name.trim(),
        channel: "whatsapp",
        message_template: template || undefined,
      });
      setName("");
      setTemplate("");
      await load();
      setSelectedId(created.id);
      setNotice("Campaign created");
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAddPhones() {
    if (!selectedId || !phones.trim()) return;
    setBusy(true);
    try {
      const list = phones
        .split(/[\s,;]+/)
        .map((p) => p.trim())
        .filter(Boolean);
      await addCampaignRecipients(selectedId, { phones: list });
      setPhones("");
      await load();
      await loadRecipients(selectedId);
      setNotice(`Added ${list.length} phone(s)`);
    } catch (err) {
      setError(errMessage(err, "Add recipients failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDryRun() {
    if (!selectedId) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await runCampaign(selectedId, { dry_run: true });
      await load();
      await loadRecipients(selectedId);
      setNotice(`Dry run sent ${result.sent} (no Meta call)`);
    } catch (err) {
      setError(errMessage(err, "Run failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onLiveRun() {
    if (!selectedId) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await runCampaign(selectedId, { dry_run: false });
      await load();
      await loadRecipients(selectedId);
      setNotice(`Sent ${result.sent}, failed ${result.failed}`);
    } catch (err) {
      setError(errMessage(err, "Live run failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="WhatsApp campaign runs"
        description="Dry-run and live send controls for WhatsApp (and email) campaigns. Studio canvas & manage table live in Marketing Studio."
      />
      <p className="rounded-[8px] border border-line bg-bg-muted/50 px-4 py-3 text-sm text-text-muted">
        Looking for HubSpot-style Marketing Studio?{" "}
        <a href="/app/marketing/campaigns" className="font-medium text-info hover:underline">
          Open campaigns table
        </a>{" "}
        or{" "}
        <a href="/app/marketing" className="font-medium text-info hover:underline">
          Studio overview
        </a>
        .
      </p>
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
          className="rounded-xl border border-line px-3 py-2 text-sm"
          placeholder="Campaign name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm md:col-span-2"
          placeholder="Message body (text) or leave blank if using Meta template later"
          value={template}
          onChange={(e) => setTemplate(e.target.value)}
        />
        <button
          type="button"
          disabled={busy || !name.trim()}
          onClick={() => void onCreate()}
          className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
        >
          Create
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <section className="rounded-3xl border border-black/5 bg-white/80 p-3 shadow-sm">
          {items.length === 0 ? (
            <p className="p-3 text-sm text-text-muted">No campaigns yet.</p>
          ) : (
            <ul className="space-y-1">
              {items.map((c) => {
                const active = c.id === selectedId;
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(c.id)}
                      className={`w-full rounded-2xl px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-sky-50 ring-1 ring-sky-200"
                          : "hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm font-bold text-text">
                          {c.name}
                        </span>
                        <StatusPill
                          tone={
                            c.status === "completed"
                              ? "success"
                              : c.status === "running"
                                ? "info"
                                : "muted"
                          }
                        >
                          {c.status}
                        </StatusPill>
                      </div>
                      <div className="mt-0.5 text-[11px] text-text-muted">
                        sent {c.stats?.sent ?? 0}/{c.stats?.total ?? 0}
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          {!selected ? (
            <p className="text-sm text-text-muted">Select a campaign.</p>
          ) : (
            <>
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-text">{selected.name}</h2>
                <StatusPill tone="muted">{selected.channel}</StatusPill>
                <StatusPill tone="info">{selected.status}</StatusPill>
              </div>
              <p className="mb-4 text-sm text-text-muted whitespace-pre-wrap">
                {selected.message_template || "No message body"}
              </p>

              <div className="mb-4 flex flex-wrap gap-2">
                <input
                  className="h-9 min-w-[220px] flex-1 rounded-xl border border-line px-3 text-xs"
                  placeholder="Add phones (+91…, comma-separated)"
                  value={phones}
                  onChange={(e) => setPhones(e.target.value)}
                />
                <button
                  type="button"
                  disabled={busy || !phones.trim()}
                  onClick={() => void onAddPhones()}
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold disabled:opacity-50"
                >
                  Add recipients
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onDryRun()}
                  className="rounded-full bg-primary px-3 py-1.5 text-xs font-normal text-white disabled:opacity-50"
                >
                  Dry run
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onLiveRun()}
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold disabled:opacity-50"
                >
                  Live send
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void cancelCampaign(selected.id).then(load).catch((err) =>
                      setError(errMessage(err, "Cancel failed")),
                    )
                  }
                  className="rounded-xl border border-line px-3 py-2 text-xs font-bold disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void deleteCampaign(selected.id).then(load).catch((err) =>
                      setError(errMessage(err, "Delete failed")),
                    )
                  }
                  className="rounded-xl text-xs font-bold text-red-600 disabled:opacity-50"
                >
                  Delete
                </button>
              </div>

              <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-text-soft">
                Recipients ({recipients.length})
              </h3>
              {recipients.length === 0 ? (
                <p className="text-sm text-text-muted">No recipients yet.</p>
              ) : (
                <ul className="max-h-[360px] space-y-1 overflow-y-auto">
                  {recipients.map((r) => (
                    <li
                      key={r.id}
                      className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-sm"
                    >
                      <span>{r.phone_e164}</span>
                      <StatusPill
                        tone={
                          r.status === "sent"
                            ? "success"
                            : r.status === "failed"
                              ? "warn"
                              : "muted"
                        }
                      >
                        {r.status}
                      </StatusPill>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
