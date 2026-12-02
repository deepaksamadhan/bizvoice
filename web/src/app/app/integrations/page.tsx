"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { PageHeader } from "@/components/PageHeader";
import { SlideOver } from "@/components/crm";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getCrmSettings,
  putCrmSettings,
} from "@/lib/api/crmViews";
import {
  disconnectGoogle,
  getGoogleAuthUrl,
  getGoogleStatus,
  syncGoogle,
  type GoogleStatus,
} from "@/lib/api/google";
import {
  applyBizCrmPreset,
  createIntegrationAction,
  createIntegrationConnection,
  deleteIntegrationConnection,
  dispatchIntegration,
  listIntegrationActions,
  listIntegrationCatalog,
  listIntegrationConnections,
  listIntegrationLogs,
  type IntegrationAction,
  type IntegrationConnection,
  type IntegrationLog,
} from "@/lib/api/integrations";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function IntegrationsPageInner() {
  const { ready, tenantId } = useAuth();
  const searchParams = useSearchParams();
  const [connections, setConnections] = useState<IntegrationConnection[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [actions, setActions] = useState<IntegrationAction[]>([]);
  const [logs, setLogs] = useState<IntegrationLog[]>([]);
  const [catalog, setCatalog] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [authType, setAuthType] = useState("none");
  const [authSecret, setAuthSecret] = useState("");
  const [presetBaseUrl, setPresetBaseUrl] = useState("");
  const [presetSecret, setPresetSecret] = useState("");
  const [actionKey, setActionKey] = useState("");
  const [actionPath, setActionPath] = useState("/webhook");
  const [dispatchKey, setDispatchKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [google, setGoogle] = useState<GoogleStatus | null>(null);
  const [syncModalOpen, setSyncModalOpen] = useState(false);
  const [enrichModalOpen, setEnrichModalOpen] = useState(false);
  const [syncCalendar, setSyncCalendar] = useState(true);
  const [syncContacts, setSyncContacts] = useState(true);
  const [enrichmentOn, setEnrichmentOn] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [conn, cat, logBody, gStatus, crmSettings] = await Promise.all([
        listIntegrationConnections(),
        listIntegrationCatalog(),
        listIntegrationLogs(30),
        getGoogleStatus().catch(() => null),
        getCrmSettings().catch(() => null),
      ]);
      const items = conn.items ?? [];
      setConnections(items);
      setCatalog(cat.items ?? []);
      setLogs(logBody.items ?? []);
      setGoogle(gStatus);
      if (crmSettings) setEnrichmentOn(crmSettings.contact_enrichment_enabled);
      setSelectedId((prev) => {
        if (prev && items.some((c) => c.id === prev)) return prev;
        return items[0]?.id ?? null;
      });
      const firstKey = cat.items?.[0];
      if (firstKey) {
        setActionKey((prev) => prev || firstKey);
        setDispatchKey((prev) => prev || firstKey);
      }
    } catch (err) {
      setConnections([]);
      setError(errMessage(err, "Failed to load integrations"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const g = searchParams.get("google");
    if (g === "connected") {
      setNotice("Google connected. Sync calendar & contacts, then optionally turn on enrichment.");
      setEnrichModalOpen(true);
      void load();
    } else if (g === "error") {
      setError(
        `Google connect failed: ${searchParams.get("reason") || "unknown"}`,
      );
    }
  }, [searchParams, load]);

  const loadActions = useCallback(async (connectionId: string | null) => {
    if (!connectionId) {
      setActions([]);
      return;
    }
    try {
      const body = await listIntegrationActions(connectionId);
      setActions(body.items ?? []);
    } catch (err) {
      setActions([]);
      setError(errMessage(err, "Failed to load actions"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadActions(selectedId);
  }, [ready, tenantId, selectedId, loadActions]);

  async function onCreateConnection() {
    if (!name.trim() || !baseUrl.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createIntegrationConnection({
        name: name.trim(),
        base_url: baseUrl.trim(),
        auth_type: authType,
        auth_secret: authType === "bearer" ? authSecret || undefined : undefined,
      });
      setName("");
      setBaseUrl("");
      setAuthSecret("");
      await load();
      setSelectedId(created.id);
      setNotice("Connection created");
    } catch (err) {
      setError(errMessage(err, "Create connection failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onApplyBizCrmPreset() {
    if (!presetBaseUrl.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await applyBizCrmPreset({
        base_url: presetBaseUrl.trim(),
        auth_secret: presetSecret.trim() || undefined,
      });
      setPresetSecret("");
      await load();
      setSelectedId(result.connection.id);
      setNotice(
        result.created
          ? "Biz CRM preset applied (connection + actions created)"
          : "Biz CRM preset updated",
      );
    } catch (err) {
      setError(errMessage(err, "Apply preset failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteConnection(id: string) {
    if (!confirm("Delete this connection and its actions?")) return;
    setBusy(true);
    setError(null);
    try {
      await deleteIntegrationConnection(id);
      await load();
      setNotice("Connection deleted");
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onCreateAction() {
    if (!selectedId || !actionKey.trim() || !actionPath.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await createIntegrationAction(selectedId, {
        action_key: actionKey.trim(),
        path: actionPath.trim(),
      });
      await loadActions(selectedId);
      setNotice("Action bound");
    } catch (err) {
      setError(errMessage(err, "Create action failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDispatch() {
    if (!dispatchKey.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await dispatchIntegration({
        action_key: dispatchKey.trim(),
        payload: { source: "console", at: new Date().toISOString() },
      });
      setNotice(
        result.ok
          ? `Dispatch ok (HTTP ${result.http_status ?? "—"})`
          : `Dispatch ${result.status}: ${result.error || "failed"}`,
      );
      const logBody = await listIntegrationLogs(30);
      setLogs(logBody.items ?? []);
    } catch (err) {
      setError(errMessage(err, "Dispatch failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onConnectGoogle() {
    setBusy(true);
    setError(null);
    try {
      const { url } = await getGoogleAuthUrl({
        sync_calendar: syncCalendar,
        sync_contacts: syncContacts,
      });
      window.location.href = url;
    } catch (err) {
      setError(errMessage(err, "Could not start Google OAuth"));
      setBusy(false);
    }
  }

  async function onSyncGoogle() {
    setBusy(true);
    setError(null);
    try {
      const result = await syncGoogle({
        calendar: syncCalendar,
        contacts: syncContacts,
      });
      setNotice(
        `Synced ${result.contacts_upserted} contacts and ${result.calendar_events} calendar events.`,
      );
      setSyncModalOpen(false);
      setEnrichModalOpen(true);
      await load();
    } catch (err) {
      setError(errMessage(err, "Google sync failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDisconnectGoogle() {
    if (!confirm("Disconnect Google Calendar & Contacts?")) return;
    setBusy(true);
    try {
      await disconnectGoogle();
      setNotice("Google disconnected");
      await load();
    } catch (err) {
      setError(errMessage(err, "Disconnect failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onToggleEnrichment(enabled: boolean) {
    setBusy(true);
    try {
      await putCrmSettings({ contact_enrichment_enabled: enabled });
      setEnrichmentOn(enabled);
      setEnrichModalOpen(false);
      setNotice(
        enabled
          ? "Contact enrichment turned on — use Enrich on a contact detail page."
          : "Contact enrichment turned off",
      );
    } catch (err) {
      setError(errMessage(err, "Could not update enrichment setting"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integrations"
        description="Google Calendar & Contacts, enrichment, HTTP webhooks, and Biz CRM preset."
      />

      {error ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
              Connect Gmail
            </h2>
            <p className="mt-1 text-xs text-text-muted">
              Connect your email to sync contacts and conversations in one
              place. BizVoice uses this connection to organize communication
              history and enrich profiles with job titles, locations, and more.
            </p>
          </div>
          <StatusPill
            tone={
              google?.connected
                ? "success"
                : google?.configured
                  ? "info"
                  : "muted"
            }
          >
            {google?.connected
              ? "Connected"
              : google?.configured
                ? "Ready"
                : "Not configured"}
          </StatusPill>
        </div>
        {google?.last_synced_at ? (
          <p className="mb-3 text-xs text-text-soft">
            Last sync: {new Date(google.last_synced_at).toLocaleString()}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {!google?.connected ? (
            <button
              type="button"
              disabled={busy || !google?.configured}
              onClick={() => setSyncModalOpen(true)}
              className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
            >
              Connect Google
            </button>
          ) : (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => setSyncModalOpen(true)}
                className="rounded-xl bg-teal-700 px-4 py-2 text-sm font-bold text-white disabled:opacity-50"
              >
                Sync now
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void onDisconnectGoogle()}
                className="rounded-xl border border-line px-4 py-2 text-sm font-semibold text-text-muted"
              >
                Disconnect
              </button>
            </>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => setEnrichModalOpen(true)}
            className="rounded-xl border border-line px-4 py-2 text-sm font-semibold"
          >
            Enrichment: {enrichmentOn ? "On" : "Off"}
          </button>
        </div>
        {!google?.configured ? (
          <p className="mt-3 text-xs text-amber-800">
            Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI
            on the API to enable Connect.
          </p>
        ) : null}
      </section>

      <SlideOver
        open={syncModalOpen}
        title="Choose what to sync"
        onClose={() => setSyncModalOpen(false)}
        footer={
          <button
            type="button"
            disabled={busy || (!syncCalendar && !syncContacts)}
            onClick={() =>
              void (google?.connected ? onSyncGoogle() : onConnectGoogle())
            }
            className="rounded-xl bg-primary px-4 py-2.5 text-sm font-bold text-white disabled:opacity-40"
          >
            {google?.connected ? "Sync" : "Connect Google"}
          </button>
        }
      >
        <p className="mb-4 text-sm text-text-muted">
          Pick Calendar events and/or Google Contacts. Email history ingest is
          out of scope for this release.
        </p>
        <label className="mb-3 flex items-center gap-3 rounded-xl border border-line px-3 py-3">
          <input
            type="checkbox"
            checked={syncCalendar}
            onChange={(e) => setSyncCalendar(e.target.checked)}
          />
          <span>
            <span className="block text-sm font-semibold">Calendar</span>
            <span className="text-xs text-text-muted">
              Upcoming primary calendar events → meetings
            </span>
          </span>
        </label>
        <label className="mb-3 flex items-center gap-3 rounded-xl border border-line px-3 py-3">
          <input
            type="checkbox"
            checked={syncContacts}
            onChange={(e) => setSyncContacts(e.target.checked)}
          />
          <span>
            <span className="block text-sm font-semibold">Contacts</span>
            <span className="text-xs text-text-muted">
              Upsert BizVoice contacts by email / phone
            </span>
          </span>
        </label>
      </SlideOver>

      <SlideOver
        open={enrichModalOpen}
        title="Richer contacts, automatically"
        onClose={() => setEnrichModalOpen(false)}
        footer={
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void onToggleEnrichment(true)}
              className="rounded-xl bg-primary px-4 py-2.5 text-sm font-bold text-white"
            >
              Turn on enrichment
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onToggleEnrichment(false)}
              className="rounded-xl border border-line px-4 py-2.5 text-sm font-semibold"
            >
              Skip
            </button>
          </div>
        }
      >
        <p className="text-sm text-text-muted">
          When enabled, Enrich on a contact fills missing company and notes from
          the public email domain (work addresses only). Currently{" "}
          <strong>{enrichmentOn ? "on" : "off"}</strong>.
        </p>
      </SlideOver>

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <h2 className="mb-1 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
          Apply Biz CRM preset
        </h2>
        <p className="mb-3 text-xs text-text-muted">
          IID / Biz CRM is configured here via the Integration Engine — not a
          code fork. Creates (or updates) a <code>biz_crm</code> connection with
          call-completed, customer lookup, WhatsApp, and lead-sync actions.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            className="h-10 min-w-[220px] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
            placeholder="https://crm.example.com"
            value={presetBaseUrl}
            onChange={(e) => setPresetBaseUrl(e.target.value)}
          />
          <input
            className="h-10 min-w-[180px] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
            placeholder="Service token (optional)"
            type="password"
            value={presetSecret}
            onChange={(e) => setPresetSecret(e.target.value)}
          />
          <button
            type="button"
            disabled={busy || !presetBaseUrl.trim()}
            onClick={() => void onApplyBizCrmPreset()}
            className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
          >
            Apply Biz CRM preset
          </button>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            New connection
          </h2>
          <div className="space-y-3">
            <input
              className="h-10 w-full rounded-xl border border-black/10 bg-white px-3 text-sm"
              placeholder="Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <input
              className="h-10 w-full rounded-xl border border-black/10 bg-white px-3 text-sm"
              placeholder="https://hooks.example.com"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
            <div className="flex gap-2">
              <select
                className="h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={authType}
                onChange={(e) => setAuthType(e.target.value)}
              >
                <option value="none">Auth: none</option>
                <option value="bearer">Auth: bearer</option>
              </select>
              {authType === "bearer" ? (
                <input
                  className="h-10 flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
                  placeholder="Bearer secret"
                  type="password"
                  value={authSecret}
                  onChange={(e) => setAuthSecret(e.target.value)}
                />
              ) : null}
            </div>
            <button
              type="button"
              disabled={busy || !name.trim() || !baseUrl.trim()}
              onClick={() => void onCreateConnection()}
              className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
            >
              Create connection
            </button>
          </div>
        </section>

        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            Test dispatch
          </h2>
          <div className="flex flex-wrap gap-2">
            <select
              className="h-10 min-w-[200px] rounded-xl border border-black/10 bg-white px-3 text-sm"
              value={dispatchKey}
              onChange={(e) => setDispatchKey(e.target.value)}
            >
              {catalog.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy || !dispatchKey}
              onClick={() => void onDispatch()}
              className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-bold text-white disabled:opacity-50"
            >
              Dispatch
            </button>
          </div>
          <p className="mt-2 text-xs text-text-muted">
            Uses active bindings for the selected action key and writes a log row.
          </p>
        </section>
      </div>

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            Connections
          </h2>
          <StatusPill tone={loading ? "info" : "success"}>
            {loading ? "Loading" : `${connections.length} connected`}
          </StatusPill>
        </div>
        {connections.length === 0 && !loading ? (
          <p className="text-sm text-text-muted">No connections yet.</p>
        ) : (
          <ul className="space-y-2">
            {connections.map((c) => {
              const active = c.id === selectedId;
              return (
                <li
                  key={c.id}
                  className={`flex items-center justify-between gap-3 rounded-2xl border px-3 py-2.5 ${
                    active
                      ? "border-sky-300 bg-sky-50/80"
                      : "border-black/5 bg-white"
                  }`}
                >
                  <button
                    type="button"
                    className="min-w-0 flex-1 text-left"
                    onClick={() => setSelectedId(c.id)}
                  >
                    <div className="truncate text-sm font-bold text-text">
                      {c.name}
                    </div>
                    <div className="truncate text-xs text-text-muted">
                      {c.provider} · {c.base_url}
                    </div>
                  </button>
                  <StatusPill tone={c.status === "active" ? "success" : "muted"}>
                    {c.status}
                  </StatusPill>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void onDeleteConnection(c.id)}
                    className="rounded-lg px-2 py-1 text-xs font-bold text-rose-600 hover:bg-rose-50"
                  >
                    Delete
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {selectedId ? (
        <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
            Actions on selected connection
          </h2>
          <div className="mb-4 flex flex-wrap gap-2">
            <select
              className="h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
              value={actionKey}
              onChange={(e) => setActionKey(e.target.value)}
            >
              {catalog.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
            <input
              className="h-10 min-w-[160px] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
              placeholder="/path"
              value={actionPath}
              onChange={(e) => setActionPath(e.target.value)}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => void onCreateAction()}
              className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
            >
              Bind action
            </button>
          </div>
          {actions.length === 0 ? (
            <p className="text-sm text-text-muted">No actions bound.</p>
          ) : (
            <ul className="space-y-2">
              {actions.map((a) => (
                <li
                  key={a.id}
                  className="flex items-center justify-between rounded-2xl border border-black/5 px-3 py-2 text-sm"
                >
                  <span className="font-semibold">{a.action_key}</span>
                  <span className="text-text-muted">
                    {a.http_method} {a.path}
                  </span>
                  <StatusPill tone={a.enabled ? "success" : "muted"}>
                    {a.enabled ? "enabled" : "disabled"}
                  </StatusPill>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
        <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
          Recent logs
        </h2>
        {logs.length === 0 ? (
          <p className="text-sm text-text-muted">No dispatch logs yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead>
                <tr className="border-b border-black/5 text-xs uppercase tracking-wide text-text-soft">
                  <th className="py-2 pr-3 font-bold">When</th>
                  <th className="py-2 pr-3 font-bold">Action</th>
                  <th className="py-2 pr-3 font-bold">Status</th>
                  <th className="py-2 pr-3 font-bold">HTTP</th>
                  <th className="py-2 font-bold">Error</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id} className="border-b border-black/5">
                    <td className="py-2 pr-3 text-xs text-text-muted">
                      {log.created_at
                        ? new Date(log.created_at).toLocaleString()
                        : "—"}
                    </td>
                    <td className="py-2 pr-3 font-semibold">{log.action_key}</td>
                    <td className="py-2 pr-3">
                      <StatusPill
                        tone={
                          log.status === "success" || log.status === "ok"
                            ? "success"
                            : log.status === "error" || log.status === "failed"
                              ? "warn"
                              : "muted"
                        }
                      >
                        {log.status}
                      </StatusPill>
                    </td>
                    <td className="py-2 pr-3">{log.http_status ?? "—"}</td>
                    <td className="py-2 text-xs text-rose-600">
                      {log.error || "—"}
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

export default function IntegrationsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading integrations…</p>
      }
    >
      <IntegrationsPageInner />
    </Suspense>
  );
}
