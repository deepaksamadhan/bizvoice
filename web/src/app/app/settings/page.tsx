"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { listAgents, type AgentItem } from "@/lib/api/platform";
import {
  createApiKey,
  createWhatsAppAccount,
  getTenant,
  listApiKeys,
  listWhatsAppAccounts,
  revokeApiKey,
  updateTenant,
  updateWhatsAppAccount,
  type ApiKeyItem,
  type TenantDetail,
  type WhatsAppAccountItem,
} from "@/lib/api/tenants";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function CreateWhatsAppAccountForm({
  tenantId,
  agents,
  onCreated,
}: {
  tenantId: string;
  agents: AgentItem[];
  onCreated: () => void;
}) {
  const [phoneNumberId, setPhoneNumberId] = useState("");
  const [businessAccountId, setBusinessAccountId] = useState("");
  const [displayPhone, setDisplayPhone] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [verifyToken, setVerifyToken] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [agentId, setAgentId] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!phoneNumberId.trim()) return;
    setPending(true);
    setError(null);
    setOk(null);
    try {
      await createWhatsAppAccount(tenantId, {
        phone_number_id: phoneNumberId.trim(),
        business_account_id: businessAccountId.trim() || null,
        display_phone_number: displayPhone.trim() || null,
        access_token: accessToken.trim() || null,
        verify_token: verifyToken.trim() || null,
        app_secret: appSecret.trim() || null,
        agent_id: agentId || null,
      });
      setPhoneNumberId("");
      setBusinessAccountId("");
      setDisplayPhone("");
      setAccessToken("");
      setVerifyToken("");
      setAppSecret("");
      setAgentId("");
      setOk("WhatsApp account created");
      onCreated();
    } catch (err) {
      setError(errMessage(err, "Could not create WhatsApp account"));
    } finally {
      setPending(false);
    }
  }

  return (
    <form
      onSubmit={onSubmit}
      className="space-y-3 rounded-2xl border border-dashed border-line p-4"
    >
      <div className="text-sm font-bold">Link WhatsApp account</div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-xs font-semibold">
          Phone number ID
          <input
            value={phoneNumberId}
            onChange={(e) => setPhoneNumberId(e.target.value)}
            required
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold">
          Business account ID
          <input
            value={businessAccountId}
            onChange={(e) => setBusinessAccountId(e.target.value)}
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold">
          Display phone
          <input
            value={displayPhone}
            onChange={(e) => setDisplayPhone(e.target.value)}
            placeholder="1555…"
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold">
          Access token
          <input
            type="password"
            value={accessToken}
            onChange={(e) => setAccessToken(e.target.value)}
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold">
          Verify token (optional)
          <input
            type="password"
            value={verifyToken}
            onChange={(e) => setVerifyToken(e.target.value)}
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold">
          App secret (optional)
          <input
            type="password"
            value={appSecret}
            onChange={(e) => setAppSecret(e.target.value)}
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 font-mono text-sm"
          />
        </label>
        <label className="block text-xs font-semibold sm:col-span-2">
          Bot agent for this number
          <select
            value={agentId}
            onChange={(e) => setAgentId(e.target.value)}
            className="mt-1 h-10 w-full rounded-xl border border-line bg-white px-3 text-sm"
          >
            <option value="">Tenant default / channel agent</option>
            {agents.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error ? (
        <p className="text-xs font-medium text-rose-700">{error}</p>
      ) : null}
      {ok ? <p className="text-xs font-medium text-emerald-700">{ok}</p> : null}
      <button
        type="submit"
        disabled={pending || !phoneNumberId.trim()}
        className="h-9 rounded-xl border border-line bg-white px-3 text-xs font-bold disabled:opacity-60"
      >
        {pending ? "Creating…" : "Create account"}
      </button>
    </form>
  );
}

export default function SettingsPage() {
  const { ready, tenantId, tenants } = useAuth();
  const tenantLabel =
    tenants.find((t) => t.id === tenantId)?.name ?? tenantId ?? "—";

  const [tenant, setTenant] = useState<TenantDetail | null>(null);
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [waAccounts, setWaAccounts] = useState<WhatsAppAccountItem[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [crmWebhookUrl, setCrmWebhookUrl] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [greeting, setGreeting] = useState("");
  const [whatsappEnabled, setWhatsappEnabled] = useState(true);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [whatsappAutoReply, setWhatsappAutoReply] = useState<"env" | "on" | "off">(
    "env",
  );
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMsg, setProfileMsg] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [newKeyName, setNewKeyName] = useState("");
  const [creatingKey, setCreatingKey] = useState(false);
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const [waTokenDraft, setWaTokenDraft] = useState("");
  const [savingWaToken, setSavingWaToken] = useState(false);
  const [waTokenMsg, setWaTokenMsg] = useState<string | null>(null);
  const [waTokenError, setWaTokenError] = useState<string | null>(null);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setLoadError(null);
    setProfileMsg(null);
    setProfileError(null);
    setKeyError(null);
    setRevealedKey(null);
    setWaTokenMsg(null);
    setWaTokenError(null);
    try {
      const [detail, keyList, waList, agentList] = await Promise.all([
        getTenant(id),
        listApiKeys(id).catch((err: unknown) => {
          if (err instanceof ApiError && err.status === 403) {
            return { items: [] as ApiKeyItem[] };
          }
          throw err;
        }),
        listWhatsAppAccounts(id).catch((err: unknown) => {
          if (err instanceof ApiError && err.status === 403) {
            return { items: [] as WhatsAppAccountItem[] };
          }
          throw err;
        }),
        listAgents().catch(() => ({ items: [] as AgentItem[] })),
      ]);
      setTenant(detail);
      setName(detail.name ?? "");
      setCrmWebhookUrl(detail.crm_webhook_url ?? "");
      setSystemPrompt(detail.system_prompt ?? "");
      setGreeting(detail.greeting ?? "");
      setWhatsappEnabled(Boolean(detail.whatsapp_enabled));
      setVoiceEnabled(Boolean(detail.voice_enabled));
      setWhatsappAutoReply(
        detail.whatsapp_auto_reply === null || detail.whatsapp_auto_reply === undefined
          ? "env"
          : detail.whatsapp_auto_reply
            ? "on"
            : "off",
      );
      setKeys(keyList.items ?? []);
      setWaAccounts(waList.items ?? []);
      setAgents(agentList.items ?? []);
    } catch (err) {
      setTenant(null);
      setKeys([]);
      setWaAccounts([]);
      setLoadError(errMessage(err, "Failed to load tenant settings"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    if (!tenantId) {
      setLoading(false);
      setLoadError("Select a tenant to manage settings.");
      setTenant(null);
      setKeys([]);
      return;
    }
    void load(tenantId);
  }, [ready, tenantId, load]);

  async function onSaveProfile(e: FormEvent) {
    e.preventDefault();
    if (!tenantId) return;
    setSavingProfile(true);
    setProfileMsg(null);
    setProfileError(null);
    try {
      await updateTenant(tenantId, {
        name: name.trim(),
        crm_webhook_url: crmWebhookUrl.trim() || null,
        system_prompt: systemPrompt.trim() || null,
        greeting: greeting.trim() || null,
        whatsapp_enabled: whatsappEnabled,
        voice_enabled: voiceEnabled,
        whatsapp_auto_reply:
          whatsappAutoReply === "env"
            ? null
            : whatsappAutoReply === "on",
      });
      setProfileMsg("Saved");
      await load(tenantId);
    } catch (err) {
      setProfileError(errMessage(err, "Could not save tenant"));
    } finally {
      setSavingProfile(false);
    }
  }

  async function onCreateKey(e: FormEvent) {
    e.preventDefault();
    if (!tenantId || !newKeyName.trim()) return;
    setCreatingKey(true);
    setKeyError(null);
    setRevealedKey(null);
    try {
      const created = await createApiKey(tenantId, newKeyName.trim());
      setRevealedKey(created.api_key);
      setNewKeyName("");
      const keyList = await listApiKeys(tenantId);
      setKeys(keyList.items ?? []);
    } catch (err) {
      setKeyError(errMessage(err, "Could not create API key"));
    } finally {
      setCreatingKey(false);
    }
  }

  async function onRevoke(keyId: string) {
    if (!tenantId) return;
    if (!window.confirm("Revoke this API key? Integrations using it will stop working.")) {
      return;
    }
    setRevokingId(keyId);
    setKeyError(null);
    try {
      await revokeApiKey(tenantId, keyId);
      const keyList = await listApiKeys(tenantId);
      setKeys(keyList.items ?? []);
    } catch (err) {
      setKeyError(errMessage(err, "Could not revoke API key"));
    } finally {
      setRevokingId(null);
    }
  }

  async function copyRevealed() {
    if (!revealedKey) return;
    try {
      await navigator.clipboard.writeText(revealedKey);
    } catch {
      // ignore clipboard failures
    }
  }

  return (
    <div>
      <PageHeader
        title="Settings"
        description={`Tenant profile, kill switches, and API keys for ${tenantLabel}.`}
        actions={
          <div className="flex flex-wrap gap-2">
            <Link
              href="/app/settings/organization"
              className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold text-text"
            >
              Organization
            </Link>
            <Link
              href="/app/settings/access"
              className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold text-text"
            >
              Members & roles
            </Link>
          </div>
        }
      />

      {!ready || loading ? (
        <p className="text-sm text-text-muted">Loading settings…</p>
      ) : loadError && !tenant ? (
        <p className="rounded-2xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {loadError}
        </p>
      ) : tenant ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <form onSubmit={onSaveProfile} className="card space-y-4 p-6">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-bold">Tenant profile</h2>
              <StatusPill tone={tenant.status === "active" ? "success" : "warn"}>
                {tenant.status}
              </StatusPill>
            </div>

            <div className="text-xs text-text-soft">
              ID <code className="font-mono text-text-muted">{tenant.id}</code>
              {tenant.role ? (
                <>
                  {" · "}
                  Role <span className="font-semibold text-text">{tenant.role}</span>
                </>
              ) : null}
            </div>

            <label className="block text-sm font-semibold text-text">
              Display name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
              />
            </label>

            <label className="block text-sm font-semibold text-text">
              CRM webhook URL
              <input
                type="url"
                value={crmWebhookUrl}
                onChange={(e) => setCrmWebhookUrl(e.target.value)}
                placeholder="https://…"
                className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
              />
            </label>

            <div className="rounded-2xl border border-sky-100 bg-sky-50/70 px-4 py-3 text-xs leading-relaxed text-sky-950">
              Live WhatsApp and voice bots use the{" "}
              <Link href="/app/agent" className="font-bold underline">
                Agents
              </Link>{" "}
              published prompt when a channel is linked. The fields below are{" "}
              <strong>fallback only</strong> when no published agent applies.
            </div>

            <label className="block text-sm font-semibold text-text">
              Fallback system prompt
              <textarea
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                rows={3}
                placeholder="Used only if no published agent prompt is available…"
                className="mt-1.5 w-full rounded-2xl border border-line bg-white px-3 py-2 text-sm outline-none focus:border-sky-300"
              />
            </label>

            <label className="block text-sm font-semibold text-text">
              Fallback greeting
              <input
                value={greeting}
                onChange={(e) => setGreeting(e.target.value)}
                placeholder="Hi — thanks for reaching out…"
                className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300"
              />
            </label>

            {tenant?.platform ? (
              <div className="space-y-2 rounded-2xl border border-line bg-bg-muted/40 p-4 text-sm">
                <div className="font-bold">Platform WhatsApp status</div>
                <ul className="space-y-1 text-xs text-text-muted">
                  <li>
                    OpenAI key:{" "}
                    {tenant.platform.openai_configured ? "configured" : "missing"}
                  </li>
                  <li>
                    Env verify token:{" "}
                    {tenant.platform.whatsapp_verify_token_configured
                      ? "set"
                      : "not set"}
                  </li>
                  <li>
                    Env app secret:{" "}
                    {tenant.platform.whatsapp_app_secret_configured
                      ? "set"
                      : "not set"}
                  </li>
                  <li>
                    Env auto-reply default:{" "}
                    {tenant.platform.whatsapp_auto_reply_env ? "on" : "off"}
                  </li>
                  <li>
                    Webhook:{" "}
                    <code className="font-mono">
                      {tenant.platform.webhook_path}
                    </code>
                  </li>
                </ul>
              </div>
            ) : null}

            <div className="space-y-3 rounded-2xl border border-line bg-bg-muted/40 p-4">
              <div className="text-sm font-bold">Kill switches</div>
              <label className="flex items-center justify-between gap-3 text-sm">
                <span>WhatsApp enabled</span>
                <input
                  type="checkbox"
                  checked={whatsappEnabled}
                  onChange={(e) => setWhatsappEnabled(e.target.checked)}
                  className="h-4 w-4 accent-sky-600"
                />
              </label>
              <label className="block text-sm">
                <span className="font-medium">WhatsApp auto-reply</span>
                <select
                  value={whatsappAutoReply}
                  onChange={(e) =>
                    setWhatsappAutoReply(e.target.value as "env" | "on" | "off")
                  }
                  className="mt-1.5 h-10 w-full rounded-xl border border-line bg-white px-3 text-sm"
                >
                  <option value="env">
                    Use platform env (effective:{" "}
                    {tenant?.whatsapp_auto_reply_effective ? "on" : "off"})
                  </option>
                  <option value="on">Always on for this tenant</option>
                  <option value="off">Always off for this tenant</option>
                </select>
              </label>
              <label className="flex items-center justify-between gap-3 text-sm">
                <span>Voice enabled</span>
                <input
                  type="checkbox"
                  checked={voiceEnabled}
                  onChange={(e) => setVoiceEnabled(e.target.checked)}
                  className="h-4 w-4 accent-sky-600"
                />
              </label>
            </div>

            {profileError ? (
              <p className="rounded-2xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
                {profileError}
              </p>
            ) : null}
            {profileMsg ? (
              <p className="rounded-2xl bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700">
                {profileMsg}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={savingProfile}
              className="h-11 rounded-full bg-primary px-5 text-sm font-bold text-white shadow-lg disabled:opacity-60"
            >
              {savingProfile ? "Saving…" : "Save changes"}
            </button>
          </form>

          <div className="card space-y-4 p-6">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-bold">API keys</h2>
              <StatusPill tone="info">{keys.filter((k) => !k.revoked_at).length} active</StatusPill>
            </div>

            <form onSubmit={onCreateKey} className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <label className="block flex-1 text-sm font-semibold text-text">
                New key name
                <input
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  placeholder="e.g. production webhook"
                  required
                  className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
                />
              </label>
              <button
                type="submit"
                disabled={creatingKey || !newKeyName.trim()}
                className="h-11 shrink-0 rounded-2xl border border-line bg-white px-4 text-sm font-bold text-text disabled:opacity-60"
              >
                {creatingKey ? "Creating…" : "Create key"}
              </button>
            </form>

            {revealedKey ? (
              <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
                <div className="mb-2 text-xs font-bold uppercase tracking-wide text-amber-800">
                  Copy now — shown once
                </div>
                <code className="block break-all font-mono text-xs text-amber-950">
                  {revealedKey}
                </code>
                <button
                  type="button"
                  onClick={() => void copyRevealed()}
                  className="mt-3 text-xs font-bold text-amber-900 underline"
                >
                  Copy to clipboard
                </button>
              </div>
            ) : null}

            {keyError ? (
              <p className="rounded-2xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
                {keyError}
              </p>
            ) : null}

            <ul className="divide-y divide-line">
              {keys.length === 0 ? (
                <li className="py-3 text-sm text-text-muted">No API keys yet.</li>
              ) : (
                keys.map((key) => {
                  const revoked = Boolean(key.revoked_at);
                  return (
                    <li
                      key={key.id}
                      className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="truncate text-sm font-semibold">{key.name}</span>
                          <StatusPill tone={revoked ? "muted" : "success"}>
                            {revoked ? "Revoked" : "Active"}
                          </StatusPill>
                        </div>
                        <code className="mt-1 block truncate font-mono text-xs text-text-muted">
                          {key.key_prefix}••••
                        </code>
                        {key.created_at ? (
                          <div className="mt-1 text-[11px] text-text-soft">
                            Created {new Date(key.created_at).toLocaleString()}
                          </div>
                        ) : null}
                      </div>
                      {!revoked ? (
                        <button
                          type="button"
                          disabled={revokingId === key.id}
                          onClick={() => void onRevoke(key.id)}
                          className="h-9 shrink-0 rounded-xl border border-rose-200 bg-rose-50 px-3 text-xs font-bold text-rose-700 disabled:opacity-60"
                        >
                          {revokingId === key.id ? "Revoking…" : "Revoke"}
                        </button>
                      ) : null}
                    </li>
                  );
                })
              )}
            </ul>
          </div>

          <div className="card space-y-4 p-6 lg:col-span-2">
            <h2 className="text-lg font-bold">WhatsApp account</h2>
            <CreateWhatsAppAccountForm
              tenantId={tenant.id}
              agents={agents}
              onCreated={() => void load(tenant.id)}
            />

            {waAccounts.length === 0 ? (
              <p className="text-sm text-text-muted">
                No WhatsApp account linked yet. Use the form above after Meta
                phone_number_id is ready.
              </p>
            ) : (
              waAccounts.map((acct) => (
                <div
                  key={acct.id}
                  className="space-y-3 rounded-2xl border border-line bg-bg-muted/40 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0 text-sm">
                      <div className="font-bold">
                        {acct.display_phone_number || acct.phone_number_id}
                      </div>
                      <div className="font-mono text-xs text-text-muted">
                        phone_number_id {acct.phone_number_id}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <StatusPill tone={acct.is_active ? "success" : "muted"}>
                        {acct.is_active ? "Active" : "Inactive"}
                      </StatusPill>
                      <StatusPill tone={acct.has_access_token ? "info" : "warn"}>
                        {acct.has_access_token ? "Token set" : "No token"}
                      </StatusPill>
                      <StatusPill
                        tone={acct.has_verify_token ? "info" : "muted"}
                      >
                        {acct.has_verify_token ? "Verify set" : "No verify"}
                      </StatusPill>
                      <StatusPill
                        tone={acct.has_app_secret ? "info" : "muted"}
                      >
                        {acct.has_app_secret ? "Secret set" : "No secret"}
                      </StatusPill>
                    </div>
                  </div>
                  <p className="text-xs text-text-soft">
                    Meta OAuth 190 / expired tokens break send. Paste a fresh{" "}
                    <strong>System User</strong> permanent token from Meta Business
                    settings, then retry WhatsApp send. Per-account verify token /
                    app secret override platform env for webhook checks.
                  </p>
                  <label className="block text-sm font-semibold text-text">
                    Bot agent for this number
                    <select
                      value={acct.agent_id ?? ""}
                      onChange={(e) => {
                        if (!tenantId) return;
                        void updateWhatsAppAccount(tenantId, acct.id, {
                          agent_id: e.target.value || null,
                        })
                          .then(() => load(tenantId))
                          .catch((err) =>
                            setWaTokenError(
                              errMessage(err, "Could not update agent"),
                            ),
                          );
                      }}
                      className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm"
                    >
                      <option value="">Tenant default / channel agent</option>
                      {agents.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!tenantId) return;
                      const fd = new FormData(e.currentTarget);
                      const access = String(fd.get("access_token") || "").trim();
                      const verify = String(fd.get("verify_token") || "").trim();
                      const secret = String(fd.get("app_secret") || "").trim();
                      if (!access && !verify && !secret) return;
                      setSavingWaToken(true);
                      setWaTokenMsg(null);
                      setWaTokenError(null);
                      try {
                        await updateWhatsAppAccount(tenantId, acct.id, {
                          ...(access ? { access_token: access } : {}),
                          ...(verify ? { verify_token: verify } : {}),
                          ...(secret ? { app_secret: secret } : {}),
                        });
                        e.currentTarget.reset();
                        setWaTokenDraft("");
                        setWaTokenMsg("WhatsApp credentials updated");
                        await load(tenantId);
                      } catch (err) {
                        setWaTokenError(
                          errMessage(err, "Could not update WhatsApp credentials"),
                        );
                      } finally {
                        setSavingWaToken(false);
                      }
                    }}
                    className="space-y-2"
                  >
                    <label className="block text-sm font-semibold text-text">
                      New access token
                      <input
                        name="access_token"
                        type="password"
                        value={waTokenDraft}
                        onChange={(e) => setWaTokenDraft(e.target.value)}
                        placeholder="EAA…"
                        autoComplete="off"
                        className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 font-mono text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
                      />
                    </label>
                    <label className="block text-sm font-semibold text-text">
                      New verify token
                      <input
                        name="verify_token"
                        type="password"
                        placeholder="Optional per-account verify"
                        autoComplete="off"
                        className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 font-mono text-sm"
                      />
                    </label>
                    <label className="block text-sm font-semibold text-text">
                      New app secret
                      <input
                        name="app_secret"
                        type="password"
                        placeholder="Optional per-account app secret"
                        autoComplete="off"
                        className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 font-mono text-sm"
                      />
                    </label>
                    {waTokenError ? (
                      <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
                        {waTokenError}
                      </p>
                    ) : null}
                    {waTokenMsg ? (
                      <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700">
                        {waTokenMsg}
                      </p>
                    ) : null}
                    <button
                      type="submit"
                      disabled={savingWaToken || !waTokenDraft.trim()}
                      className="h-10 rounded-2xl border border-line bg-white px-4 text-sm font-bold disabled:opacity-60"
                    >
                      {savingWaToken ? "Saving…" : "Update token"}
                    </button>
                  </form>
                </div>
              ))
            )}

            <ul className="space-y-3 border-t border-line pt-4 text-sm">
              {[
                ["OpenAI Realtime", "Configure in API"],
                ["Vobiz DID", "Phase 1"],
                ["Biz CRM webhook", tenant.crm_webhook_url ? "URL set" : "Not set"],
              ].map(([label, state]) => (
                <li
                  key={label}
                  className="flex items-center justify-between border-b border-line pb-3 last:border-0"
                >
                  <span>{label}</span>
                  <StatusPill tone={state === "URL set" ? "success" : "warn"}>
                    {state}
                  </StatusPill>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </div>
  );
}
