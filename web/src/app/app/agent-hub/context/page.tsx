"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Building2, FileText, Lightbulb, Search, Upload } from "lucide-react";
import { AgentHubCreateMenu } from "@/components/agent-hub/CreateMenu";
import { AGENT_HUB_TABS } from "@/components/agent-hub/tabs";
import { HubShell } from "@/components/hub/HubShell";
import { StatusPill } from "@/components/StatusPill";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/Dialog";
import { DEFAULT_CONTEXT_VAULTS, CONNECTOR_ACTIONS } from "@/lib/agent-hub/builderCatalog";
import { ApiError } from "@/lib/api/client";
import {
  getAgentHubContext,
  patchAgentHubContext,
  type AgentHubBrandKit,
  type AgentHubIcp,
} from "@/lib/api/agentHub";
import {
  createKnowledgeSource,
  deleteKnowledgeSource,
  getBusinessProfile,
  ingestKnowledgeSource,
  patchKnowledgeSource,
  saveBusinessProfile,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const FALLBACK_NAV = [
  { id: "summary", label: "Summary" },
  { id: "business", label: "Business" },
  { id: "customers", label: "Customers" },
  { id: "team_process", label: "Team & process" },
  { id: "personal", label: "Personal" },
  { id: "custom", label: "Custom" },
  { id: "external_tools", label: "External tools" },
  { id: "recommendations", label: "Recommendations" },
  { id: "all_activity", label: "All activity" },
  { id: "context_vaults", label: "Context vaults" },
] as const;

function readJsonBlock<T extends Record<string, unknown>>(
  hours: Record<string, unknown> | null | undefined,
  key: string,
  fallback: T,
): T {
  const raw = hours?.[key];
  if (!raw) return fallback;
  if (typeof raw === "object" && raw !== null) return raw as T;
  if (typeof raw === "string") {
    try {
      return JSON.parse(raw) as T;
    } catch {
      return fallback;
    }
  }
  return fallback;
}

export default function AgentHubContextPage() {
  const { ready, tenantId } = useAuth();
  const [sections, setSections] = useState<{ id: string; label: string }[]>([]);
  const [active, setActive] = useState(() => {
    if (typeof window === "undefined") return "summary";
    const section = new URLSearchParams(window.location.search).get("section");
    if (section === "brand_kit") return "business";
    if (section === "knowledge") return "context_vaults";
    if (section) return section;
    return "summary";
  });
  const [business, setBusiness] = useState<Awaited<
    ReturnType<typeof getAgentHubContext>
  >["business"]>(null);
  const [sources, setSources] = useState<
    Awaited<ReturnType<typeof getAgentHubContext>>["sources"]
  >([]);
  const [recommendations, setRecommendations] = useState<
    Awaited<ReturnType<typeof getAgentHubContext>>["recommendations"]
  >([]);
  const [sourceQuery, setSourceQuery] = useState("");
  const [vaultQuery, setVaultQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [displayName, setDisplayName] = useState("");
  const [website, setWebsite] = useState("");
  const [supportEmail, setSupportEmail] = useState("");
  const [supportPhone, setSupportPhone] = useState("");
  const [timezone, setTimezone] = useState("");
  const [address, setAddress] = useState("");

  const [icp, setIcp] = useState<AgentHubIcp>({});
  const [brandKit, setBrandKit] = useState<AgentHubBrandKit>({});
  const [emailPersonality, setEmailPersonality] = useState("");
  const [salesMethodology, setSalesMethodology] = useState("");
  const [hoursJson, setHoursJson] = useState<Record<string, unknown>>({});

  const [vaultModal, setVaultModal] = useState(false);
  const [vaultName, setVaultName] = useState("");
  const [vaultDescription, setVaultDescription] = useState("");
  const [renameId, setRenameId] = useState<string | null>(null);
  const [renameName, setRenameName] = useState("");
  const [writeVaultId, setWriteVaultId] = useState<string | null>(null);
  const [writeTitle, setWriteTitle] = useState("");
  const [writeBody, setWriteBody] = useState("");

  const syncProfile = useCallback(
    (
      profile: Awaited<ReturnType<typeof getBusinessProfile>>,
      ctx?: Awaited<ReturnType<typeof getAgentHubContext>>,
    ) => {
      const hours = profile.hours_json ?? {};
      setHoursJson({ ...hours });
      setDisplayName(profile.display_name || ctx?.business?.name || "");
      setWebsite(profile.website || ctx?.business?.website || "");
      setSupportEmail(profile.support_email || ctx?.business?.support_email || "");
      setSupportPhone(profile.support_phone || ctx?.business?.support_phone || "");
      setTimezone(profile.timezone || ctx?.business?.timezone || "");
      setAddress(profile.address || ctx?.business?.address || "");
      setIcp({
        industries: ctx?.icp?.industries ?? String(hours.icp_industries ?? readJsonBlock<AgentHubIcp>(hours, "icp", {}).industries ?? ""),
        company_size: ctx?.icp?.company_size ?? String(readJsonBlock<AgentHubIcp>(hours, "icp", {}).company_size ?? ""),
        buyer_roles: ctx?.icp?.buyer_roles ?? String(readJsonBlock<AgentHubIcp>(hours, "icp", {}).buyer_roles ?? ""),
        pain_points: ctx?.icp?.pain_points ?? String(readJsonBlock<AgentHubIcp>(hours, "icp", {}).pain_points ?? ""),
      });
      const bk = ctx?.brand_kit ?? readJsonBlock<AgentHubBrandKit>(hours, "brand_kit", {});
      setBrandKit(bk);
      setEmailPersonality(
        String(hours.email_personality ?? readJsonBlock<{ text?: string }>(hours, "email_personality", {}).text ?? ""),
      );
      setSalesMethodology(String(hours.sales_methodology ?? ""));
    },
    [],
  );

  const load = useCallback(async () => {
    try {
      const [ctx, profile] = await Promise.all([
        getAgentHubContext(),
        getBusinessProfile().catch(() => null),
      ]);
      setSections(ctx.sections ?? []);
      setBusiness(ctx.business);
      setSources(ctx.sources ?? []);
      setRecommendations(ctx.recommendations ?? []);
      if (profile) syncProfile(profile, ctx);
      else if (ctx.business) {
        setDisplayName(ctx.business.name || "");
        setWebsite(ctx.business.website || "");
        setSupportEmail(ctx.business.support_email || "");
        setSupportPhone(ctx.business.support_phone || "");
        setTimezone(ctx.business.timezone || "");
        setAddress(ctx.business.address || "");
      }
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load agent context"));
    }
  }, [syncProfile]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const navItems = useMemo(() => {
    if (sections.length) return sections;
    return [...FALLBACK_NAV];
  }, [sections]);

  const filteredSources = useMemo(() => {
    const q = sourceQuery.trim().toLowerCase();
    if (!q) return sources;
    return sources.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        (s.description?.toLowerCase().includes(q) ?? false) ||
        s.source_type.toLowerCase().includes(q),
    );
  }, [sources, sourceQuery]);

  const vaultSources = useMemo(
    () =>
      sources.filter(
        (s) => !(DEFAULT_CONTEXT_VAULTS as readonly string[]).includes(s.name),
      ),
    [sources],
  );

  const brandFilled = Boolean(
    brandKit.voice || brandKit.tagline || brandKit.colors || brandKit.do_dont,
  );
  const icpFilled = Boolean(
    icp.industries || icp.company_size || icp.buyer_roles || icp.pain_points,
  );
  const coveragePct = Math.min(
    100,
    Math.round(
      (((sources.length > 0 ? 1 : 0) +
        (brandFilled ? 1 : 0) +
        (icpFilled ? 1 : 0) +
        (emailPersonality ? 1 : 0) +
        (salesMethodology ? 1 : 0)) /
        5) *
        100,
    ),
  );

  async function persistProfile(extraHours?: Record<string, unknown>) {
    setSaving(true);
    try {
      const merged = { ...hoursJson, ...extraHours };
      await saveBusinessProfile({
        display_name: displayName.trim() || null,
        website: website.trim() || null,
        support_email: supportEmail.trim() || null,
        support_phone: supportPhone.trim() || null,
        timezone: timezone.trim() || null,
        address: address.trim() || null,
        hours_json: merged,
      });
      const ctxPatch: {
        brand_kit?: AgentHubBrandKit;
        icp?: AgentHubIcp;
      } = {};
      if (extraHours && "brand_kit" in extraHours) {
        ctxPatch.brand_kit = (extraHours.brand_kit as AgentHubBrandKit) || brandKit;
      }
      if (extraHours && "icp" in extraHours) {
        ctxPatch.icp = (extraHours.icp as AgentHubIcp) || icp;
      }
      if (Object.keys(ctxPatch).length) {
        await patchAgentHubContext(ctxPatch).catch(() => undefined);
      }
      setHoursJson(merged);
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not save profile"));
    } finally {
      setSaving(false);
    }
  }

  async function onCreateVault() {
    if (!vaultName.trim()) return;
    setSaving(true);
    try {
      await createKnowledgeSource({
        name: vaultName.trim(),
        source_type: "document",
        description: vaultDescription.trim() || undefined,
      });
      setVaultModal(false);
      setVaultName("");
      setVaultDescription("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not create vault"));
    } finally {
      setSaving(false);
    }
  }

  async function onRenameVault(src: { id: string; name: string }) {
    if (!renameName.trim()) return;
    setSaving(true);
    try {
      await patchKnowledgeSource(src.id, { name: renameName.trim() });
      setRenameId(null);
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not rename vault"));
    } finally {
      setSaving(false);
    }
  }

  async function onDeleteVault(id: string, name: string) {
    if (!window.confirm(`Delete vault "${name}"?`)) return;
    setSaving(true);
    try {
      await deleteKnowledgeSource(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not delete vault"));
    } finally {
      setSaving(false);
    }
  }

  async function onIngestWrite() {
    if (!writeVaultId || !writeBody.trim()) return;
    setSaving(true);
    try {
      await ingestKnowledgeSource(writeVaultId, [
        {
          title: writeTitle.trim() || "Free-form context",
          text: writeBody.trim(),
          source: "agent_hub_context",
        },
      ]);
      setWriteVaultId(null);
      setWriteTitle("");
      setWriteBody("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not ingest text"));
    } finally {
      setSaving(false);
    }
  }

  async function onUploadFile(file: File, vaultId?: string) {
    const text = await file.text();
    let sourceId = vaultId;
    if (!sourceId) {
      const created = await createKnowledgeSource({
        name: file.name.replace(/\.[^.]+$/, "") || "Uploaded vault",
        source_type: "document",
      });
      sourceId = created.id;
    }
    await ingestKnowledgeSource(sourceId, [
      { title: file.name, text, source: file.name },
    ]);
    await load();
  }

  const vaultList = (active === "context_vaults" ? vaultSources : []).filter((s) =>
    s.name.toLowerCase().includes(vaultQuery.trim().toLowerCase()),
  );

  return (
    <HubShell
      title="Agent Hub"
      tabs={AGENT_HUB_TABS}
      actions={
        <>
          <Link
            href="/app/knowledge"
            className="inline-flex h-9 items-center rounded-[6px] border border-line-strong bg-white px-3.5 text-sm"
          >
            Knowledge base
          </Link>
          <AgentHubCreateMenu />
        </>
      }
    >
      <div className="flex flex-col gap-6 p-5 md:flex-row md:p-6">
        <nav className="w-full shrink-0 md:w-52">
          <label className="relative mb-2 block">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-soft" />
            <input
              className="h-9 w-full rounded-[6px] border border-line pl-9 pr-3 text-sm"
              placeholder="Find a context item"
            />
          </label>
          <ul className="space-y-0.5 rounded-[10px] border border-line p-1">
            {navItems.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  onClick={() => setActive(s.id)}
                  className={`w-full rounded-[6px] px-3 py-2 text-left text-sm font-medium ${
                    active === s.id ? "bg-bg-muted text-text" : "text-text-muted hover:bg-bg-muted/60"
                  }`}
                >
                  {s.label}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="min-w-0 flex-1 space-y-6">
          {error ? (
            <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
              {error}
            </p>
          ) : null}

          {active === "summary" ? (
            <section className="rounded-[10px] border border-line bg-gradient-to-br from-bg-muted/70 to-white p-5">
              <h2 className="text-sm font-semibold text-text">Context summary</h2>
              <p className="mt-1 text-xs text-text-muted">Context coverage · {coveragePct}%</p>
              <p className="mt-2 text-sm text-text-muted">
                Business knowledge {business ? "·" : "—"} · Customer knowledge {icpFilled ? "·" : "—"} ·
                Brand kit {brandFilled ? "·" : "—"} · Personal {emailPersonality ? "·" : "—"}
              </p>
              <p className="mt-3 text-xs font-semibold text-text">Why coverage matters</p>
              <p className="text-sm text-text-muted">
                Agents use your business profile and knowledge sources to ground answers.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setVaultModal(true)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-[6px] bg-primary px-3.5 text-sm font-bold text-white"
                >
                  Add custom context
                </button>
                <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-[6px] border border-line px-3.5 text-sm font-medium">
                  <Upload className="h-4 w-4" />
                  Upload file(s)
                  <input
                    type="file"
                    className="sr-only"
                    accept=".txt,.md,.csv,.json"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void onUploadFile(f).catch((err) => setError(errMessage(err, "Upload failed")));
                    }}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => setActive("context_vaults")}
                  className="inline-flex h-9 items-center rounded-[6px] border border-line px-3.5 text-sm font-medium"
                >
                  Write free-form text
                </button>
              </div>
            </section>
          ) : null}

          {active === "business" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="mb-4 text-sm font-semibold text-text">Business profile</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    ["Display name", displayName, setDisplayName],
                    ["Website", website, setWebsite],
                    ["Support email", supportEmail, setSupportEmail],
                    ["Support phone", supportPhone, setSupportPhone],
                    ["Timezone", timezone, setTimezone],
                    ["Address", address, setAddress],
                  ] as const
                ).map(([label, value, setVal]) => (
                  <label key={label} className="block text-xs font-semibold text-text-soft">
                    {label}
                    <input
                      value={value}
                      onChange={(e) => setVal(e.target.value)}
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm font-normal text-text"
                    />
                  </label>
                ))}
              </div>
              <h3 className="mb-2 mt-6 text-sm font-semibold text-text">Brand kit</h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    ["Voice", "voice"],
                    ["Tagline", "tagline"],
                    ["Colors", "colors"],
                    ["Do / Don't", "do_dont"],
                  ] as const
                ).map(([label, key]) => (
                  <label key={key} className="block text-xs font-semibold text-text-soft">
                    {label}
                    <input
                      value={brandKit[key] ?? ""}
                      onChange={(e) => setBrandKit((b) => ({ ...b, [key]: e.target.value }))}
                      className="mt-1 h-9 w-full rounded-[6px] border border-line px-2 text-sm font-normal text-text"
                    />
                  </label>
                ))}
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={() =>
                  void persistProfile({
                    brand_kit: brandKit,
                  })
                }
                className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Save business & brand
              </button>
            </section>
          ) : null}

          {active === "customers" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="text-sm font-semibold text-text">Ideal Customer Profiles</h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {(
                  [
                    ["Industries", "industries"],
                    ["Company size", "company_size"],
                    ["Buyer roles", "buyer_roles"],
                    ["Pain points", "pain_points"],
                  ] as const
                ).map(([label, key]) => (
                  <label key={key} className="block text-xs font-semibold text-text-soft">
                    {label}
                    <textarea
                      rows={2}
                      value={icp[key] ?? ""}
                      onChange={(e) => setIcp((v) => ({ ...v, [key]: e.target.value }))}
                      className="mt-1 w-full rounded-[6px] border border-line px-2 py-1.5 text-sm font-normal text-text"
                    />
                  </label>
                ))}
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={() => void persistProfile({ icp })}
                className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Save ICP
              </button>
            </section>
          ) : null}

          {active === "personal" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="text-sm font-semibold text-text">Email personality</h2>
              <textarea
                rows={4}
                value={emailPersonality}
                onChange={(e) => setEmailPersonality(e.target.value)}
                className="mt-2 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
                placeholder="Tone, sign-off, and writing style for agent emails"
              />
              <button
                type="button"
                disabled={saving}
                onClick={() => void persistProfile({ email_personality: emailPersonality })}
                className="mt-3 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Save
              </button>
            </section>
          ) : null}

          {active === "team_process" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="text-sm font-semibold text-text">Sales methodology</h2>
              <textarea
                rows={5}
                value={salesMethodology}
                onChange={(e) => setSalesMethodology(e.target.value)}
                className="mt-2 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
              />
              <button
                type="button"
                disabled={saving}
                onClick={() => void persistProfile({ sales_methodology: salesMethodology })}
                className="mt-3 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
              >
                Save
              </button>
            </section>
          ) : null}

          {active === "context_vaults" || active === "custom" ? (
            <section className="rounded-[10px] border border-line p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-text">Context vaults</h2>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setVaultModal(true)}
                    className="text-xs font-semibold text-info"
                  >
                    Create
                  </button>
                  <label className="cursor-pointer text-xs font-semibold text-info">
                    Upload
                    <input
                      type="file"
                      className="sr-only"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void onUploadFile(f).catch((err) => setError(errMessage(err, "Upload failed")));
                      }}
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => vaultSources[0] && setWriteVaultId(vaultSources[0].id)}
                    className="text-xs font-semibold text-info"
                  >
                    Write
                  </button>
                </div>
              </div>
              <label className="relative mb-3 block max-w-md">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-soft" />
                <input
                  value={vaultQuery}
                  onChange={(e) => setVaultQuery(e.target.value)}
                  className="h-9 w-full rounded-[6px] border border-line pl-9 pr-3 text-sm"
                  placeholder="Search by vault name or description"
                />
              </label>
              <ul className="divide-y divide-line rounded-[10px] border border-line">
                {vaultList.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                    <FileText className="h-4 w-4 text-text-muted" />
                    <div className="min-w-0 flex-1">
                      {renameId === s.id ? (
                        <input
                          value={renameName}
                          onChange={(e) => setRenameName(e.target.value)}
                          className="h-8 w-full max-w-xs rounded-[6px] border border-line px-2 text-sm"
                        />
                      ) : (
                        <p className="text-sm font-medium text-text">{s.name}</p>
                      )}
                      <p className="text-xs text-text-soft">{s.description || s.source_type}</p>
                    </div>
                    <StatusPill tone={s.status === "ready" ? "success" : "muted"}>{s.status}</StatusPill>
                    <div className="flex gap-2">
                      {renameId === s.id ? (
                        <button
                          type="button"
                          className="text-xs font-semibold text-info"
                          onClick={() => void onRenameVault(s)}
                        >
                          Save
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="text-xs font-semibold text-info"
                          onClick={() => {
                            setRenameId(s.id);
                            setRenameName(s.name);
                          }}
                        >
                          Rename
                        </button>
                      )}
                      <button
                        type="button"
                        className="text-xs font-semibold text-info"
                        onClick={() => setWriteVaultId(s.id)}
                      >
                        Write
                      </button>
                      <button
                        type="button"
                        className="text-xs font-semibold text-orange"
                        onClick={() => void onDeleteVault(s.id, s.name)}
                      >
                        Delete
                      </button>
                    </div>
                  </li>
                ))}
                {!vaultList.length ? (
                  <li className="px-4 py-10 text-center text-sm text-text-soft">
                    No knowledge vaults found. Create one to add context.
                  </li>
                ) : null}
              </ul>
            </section>
          ) : null}

          {active === "external_tools" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="text-sm font-semibold text-text">External tools</h2>
              <p className="mt-2 text-sm text-text-muted">
                Connectors (MCP Beta) and integrations that feed external context into agents.
              </p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {CONNECTOR_ACTIONS.map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-col rounded-[10px] border border-line bg-white p-4"
                  >
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-text">{c.label}</p>
                      {c.beta ? (
                        <StatusPill tone="muted">MCP Beta</StatusPill>
                      ) : null}
                    </div>
                    <p className="flex-1 text-xs text-text-muted">{c.type}</p>
                    <button
                      type="button"
                      className="mt-3 h-8 rounded-[6px] border border-line px-3 text-xs font-semibold"
                      onClick={() =>
                        setError(
                          `${c.label} MCP connect is stubbed — wire OAuth in Integrations when ready.`,
                        )
                      }
                    >
                      Connect
                    </button>
                  </div>
                ))}
              </div>
              <Link href="/app/integrations" className="mt-4 inline-block text-xs text-info">
                Manage integrations
              </Link>
            </section>
          ) : null}

          {active === "all_activity" ? (
            <section className="rounded-[10px] border border-line p-5">
              <h2 className="text-sm font-semibold text-text">All activity</h2>
              <p className="mt-2 text-sm text-text-muted">
                Recent context changes will appear here as the activity feed ships.
              </p>
            </section>
          ) : null}

          {active === "recommendations" ? (
            <section>
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-text">
                <Lightbulb className="h-4 w-4 text-orange" />
                Recommendations
              </h2>
              <ul className="space-y-2">
                {recommendations.map((r) => (
                  <li key={r.id}>
                    <Link
                      href={r.href}
                      className="block rounded-[10px] border border-line px-4 py-3 text-sm font-medium text-text hover:bg-bg-muted"
                    >
                      {r.title}
                    </Link>
                  </li>
                ))}
                {!recommendations.length ? (
                  <p className="text-sm text-text-soft">No recommendations at this time.</p>
                ) : null}
              </ul>
            </section>
          ) : null}

          {active === "sources" || active === "context_vaults" ? (
            <section>
              <label className="relative mb-3 block max-w-md">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-soft" />
                <input
                  value={sourceQuery}
                  onChange={(e) => setSourceQuery(e.target.value)}
                  className="h-9 w-full rounded-[6px] border border-line pl-9 pr-3 text-sm"
                  placeholder="Filter knowledge sources"
                />
              </label>
              <ul className="divide-y divide-line rounded-[10px] border border-line">
                {filteredSources.map((s) => (
                  <li key={s.id} className="flex items-center gap-3 px-4 py-3">
                    <FileText className="h-4 w-4 text-text-muted" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-text">{s.name}</p>
                      <p className="text-xs text-text-soft">
                        {s.source_type}
                        {s.status ? ` · ${s.status}` : ""}
                      </p>
                    </div>
                    <StatusPill tone={s.status === "ready" || s.status === "active" ? "success" : "muted"}>
                      {s.status}
                    </StatusPill>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {![
            "summary",
            "business",
            "customers",
            "team_process",
            "personal",
            "custom",
            "external_tools",
            "recommendations",
            "all_activity",
            "context_vaults",
            "sources",
          ].includes(active) ? (
            <section className="rounded-[10px] border border-line p-5">
              <div className="flex items-start gap-3">
                <Building2 className="h-5 w-5 text-primary" />
                <div>
                  <p className="text-sm font-semibold text-text">
                    {navItems.find((n) => n.id === active)?.label || active}
                  </p>
                  <p className="mt-1 text-sm text-text-muted">View custom context and manage linked knowledge.</p>
                  <button
                    type="button"
                    onClick={() => setActive("context_vaults")}
                    className="mt-3 inline-block text-xs text-info"
                  >
                    Manage vaults
                  </button>
                </div>
              </div>
            </section>
          ) : null}
        </div>
      </div>

      <Dialog open={vaultModal} onOpenChange={(next) => !next && setVaultModal(false)}>
        <DialogContent size="md">
          <DialogHeader>
            <DialogTitle>Create context vault</DialogTitle>
            <DialogDescription>
              Vaults store knowledge agents can use while running.
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="space-y-3 p-5">
            <input
              value={vaultName}
              onChange={(e) => setVaultName(e.target.value)}
              placeholder="Vault name"
              className="h-9 w-full rounded-[6px] border border-line px-2 text-sm"
            />
            <textarea
              value={vaultDescription}
              onChange={(e) => setVaultDescription(e.target.value)}
              placeholder="Description"
              rows={2}
              className="w-full rounded-[6px] border border-line px-2 py-1.5 text-sm"
            />
          </DialogBody>
          <DialogFooter>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setVaultModal(false)}
                className="h-9 rounded-[6px] border border-line px-3 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void onCreateVault()}
                className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
              >
                Create
              </button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(writeVaultId)}
        onOpenChange={(next) => !next && setWriteVaultId(null)}
      >
        <DialogContent size="lg">
          <DialogHeader>
            <DialogTitle>Write free-form context</DialogTitle>
            <DialogDescription>
              Ingest text into the selected vault for agent grounding.
            </DialogDescription>
          </DialogHeader>
          <DialogBody className="space-y-3 p-5">
            <input
              value={writeTitle}
              onChange={(e) => setWriteTitle(e.target.value)}
              placeholder="Document title"
              className="h-9 w-full rounded-[6px] border border-line px-2 text-sm"
            />
            <textarea
              value={writeBody}
              onChange={(e) => setWriteBody(e.target.value)}
              rows={6}
              className="w-full rounded-[6px] border border-line px-2 py-1.5 text-sm"
            />
          </DialogBody>
          <DialogFooter>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setWriteVaultId(null)}
                className="h-9 rounded-[6px] border border-line px-3 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void onIngestWrite()}
                className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
              >
                Ingest
              </button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </HubShell>
  );
}