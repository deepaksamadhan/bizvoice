"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createAgent,
  createAgentVersion,
  deleteAgent,
  listAgentChannels,
  listAgents,
  listAgentTools,
  listAgentVersions,
  listVersionTools,
  publishAgentVersion,
  replaceAgentChannels,
  replaceVersionTools,
  updateAgent,
  updateAgentVersion,
  type AgentChannelLink,
  type AgentExecutionMode,
  type AgentItem,
  type AgentToolBinding,
  type AgentVersionItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

const EXECUTION_MODES: { value: AgentExecutionMode; label: string; hint: string }[] =
  [
    { value: "ai", label: "AI", hint: "Prompt-driven replies (default)" },
    {
      value: "flow",
      label: "Flow",
      hint: "Keyword/menu steps from flow config JSON",
    },
    {
      value: "hybrid",
      label: "Hybrid",
      hint: "Try flow steps first, then AI + tools",
    },
  ];

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function AgentPage() {
  const { ready, tenantId } = useAuth();
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [toolsCatalog, setToolsCatalog] = useState<
    { name: string; description?: string }[]
  >([]);
  const [versions, setVersions] = useState<AgentVersionItem[]>([]);
  const [channels, setChannels] = useState<AgentChannelLink[]>([]);
  const [bindings, setBindings] = useState<AgentToolBinding[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draftId, setDraftId] = useState<string | null>(null);
  const [name, setName] = useState("Default agent");
  const [executionMode, setExecutionMode] =
    useState<AgentExecutionMode>("ai");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [greeting, setGreeting] = useState("");
  const [voice, setVoice] = useState("alloy");
  const [locale, setLocale] = useState("en");
  const [flowConfig, setFlowConfig] = useState(
    '{\n  "steps": [],\n  "fallback_to_ai": true\n}',
  );
  const [changeNote, setChangeNote] = useState("");
  const [channelVoice, setChannelVoice] = useState(true);
  const [channelWhatsapp, setChannelWhatsapp] = useState(false);
  const [enabledTools, setEnabledTools] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selected = agents.find((a) => a.id === selectedId) ?? null;
  const draft = versions.find((v) => v.id === draftId) ?? null;
  const published = versions.find((v) => v.status === "published") ?? null;

  const load = useCallback(async () => {
    try {
      const [a, t] = await Promise.all([listAgents(), listAgentTools()]);
      const items = a.items ?? [];
      setAgents(items);
      setToolsCatalog(
        (t.items ?? []).map((x) => ({
          name: x.name,
          description: x.description,
        })),
      );
      setSelectedId((prev) => {
        if (prev && items.some((i) => i.id === prev)) return prev;
        return items.find((i) => i.is_default)?.id ?? items[0]?.id ?? null;
      });
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load agents"));
    }
  }, []);

  const loadStudio = useCallback(async (agentId: string) => {
    try {
      const [v, c] = await Promise.all([
        listAgentVersions(agentId),
        listAgentChannels(agentId),
      ]);
      const versionItems = v.items ?? [];
      setVersions(versionItems);
      setChannels(c.items ?? []);
      setChannelVoice(
        (c.items ?? []).some((x) => x.channel === "voice") ||
          !(c.items ?? []).length,
      );
      setChannelWhatsapp(
        (c.items ?? []).some((x) => x.channel === "whatsapp"),
      );

      const nextDraft =
        versionItems.find((x) => x.status === "draft") ??
        versionItems.find((x) => x.status === "published") ??
        versionItems[0] ??
        null;
      setDraftId(nextDraft?.id ?? null);

      if (nextDraft) {
        setExecutionMode(nextDraft.execution_mode || "ai");
        setSystemPrompt(nextDraft.system_prompt || "");
        setGreeting(nextDraft.greeting || "");
        setVoice(nextDraft.voice || "alloy");
        setLocale(nextDraft.locale || "en");
        setFlowConfig(
          JSON.stringify(
            nextDraft.config_json ?? {
              steps: [],
              fallback_to_ai: true,
            },
            null,
            2,
          ),
        );
        setChangeNote(nextDraft.change_note || "");
        const tools = await listVersionTools(agentId, nextDraft.id);
        setBindings(tools.items ?? []);
        const map: Record<string, boolean> = {};
        for (const item of tools.available ?? []) {
          map[item] = false;
        }
        for (const b of tools.items ?? []) {
          map[b.tool_name] = b.enabled;
        }
        setEnabledTools(map);
      } else {
        setBindings([]);
        setEnabledTools({});
      }
    } catch (err) {
      setError(errMessage(err, "Failed to load agent studio"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!selected) return;
    setName(selected.name);
    void loadStudio(selected.id);
  }, [selected, loadStudio]);

  async function onCreate() {
    setBusy(true);
    try {
      await createAgent({
        name: name.trim() || "New agent",
        execution_mode: executionMode,
        system_prompt: systemPrompt || undefined,
        greeting: greeting || undefined,
        voice,
        is_default: agents.length === 0,
        publish: true,
      });
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  function parseFlowConfig(): Record<string, unknown> | null {
    const raw = flowConfig.trim();
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as unknown;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
      throw new Error("Flow config must be a JSON object");
    } catch (err) {
      throw new Error(
        err instanceof Error ? err.message : "Invalid flow config JSON",
      );
    }
  }

  async function ensureDraft(agentId: string): Promise<string> {
    const existing = versions.find((v) => v.status === "draft");
    if (existing) return existing.id;
    const created = await createAgentVersion(agentId, {
      system_prompt: systemPrompt,
      greeting,
      voice,
      execution_mode: executionMode,
      locale,
      config_json: parseFlowConfig(),
      change_note: changeNote || "New draft",
      copy_from_published: true,
    });
    await loadStudio(agentId);
    return created.id;
  }

  async function persistChannels(agentId: string) {
    const channelPayload = [
      ...(channelVoice ? [{ channel: "voice", is_primary: true }] : []),
      ...(channelWhatsapp
        ? [{ channel: "whatsapp", is_primary: !channelVoice }]
        : []),
    ];
    if (channelPayload.length) {
      await replaceAgentChannels(agentId, channelPayload);
    }
  }

  async function onSaveDraft() {
    if (!selected) return;
    setBusy(true);
    try {
      const configJson = parseFlowConfig();
      await updateAgent(selected.id, { name: name.trim() });
      const versionId = await ensureDraft(selected.id);
      await updateAgentVersion(selected.id, versionId, {
        system_prompt: systemPrompt,
        greeting,
        voice,
        execution_mode: executionMode,
        locale,
        config_json: configJson,
        change_note: changeNote || "Draft save",
      });
      const toolPayload = Object.entries(enabledTools).map(
        ([tool_name, enabled]) => ({ tool_name, enabled }),
      );
      if (toolPayload.length) {
        await replaceVersionTools(selected.id, versionId, toolPayload);
      }
      await persistChannels(selected.id);
      await load();
      await loadStudio(selected.id);
    } catch (err) {
      setError(errMessage(err, "Save draft failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onPublish() {
    if (!selected) return;
    setBusy(true);
    try {
      const configJson = parseFlowConfig();
      const versionId = await ensureDraft(selected.id);
      await updateAgentVersion(selected.id, versionId, {
        system_prompt: systemPrompt,
        greeting,
        voice,
        execution_mode: executionMode,
        locale,
        config_json: configJson,
        change_note: changeNote || "Publish",
      });
      const toolPayload = Object.entries(enabledTools).map(
        ([tool_name, enabled]) => ({ tool_name, enabled }),
      );
      if (toolPayload.length) {
        await replaceVersionTools(selected.id, versionId, toolPayload);
      }
      await persistChannels(selected.id);
      await publishAgentVersion(selected.id, versionId);
      await load();
      await loadStudio(selected.id);
    } catch (err) {
      setError(errMessage(err, "Publish failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Agents"
        description="Versioned prompts, execution mode, channel links, tool bindings, and publish for voice and WhatsApp."
        actions={
          <button
            type="button"
            disabled={busy}
            onClick={() => void onCreate()}
            className="rounded-xl border border-line px-4 py-2 text-sm font-semibold"
          >
            New agent
          </button>
        }
      />
      {error ? (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
        <div className="card divide-y divide-line overflow-hidden">
          {agents.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => setSelectedId(a.id)}
              className={`flex w-full items-center justify-between px-4 py-3 text-left text-sm ${
                a.id === selectedId ? "bg-bg-muted font-semibold" : ""
              }`}
            >
              <span>{a.name}</span>
              {a.is_default ? <StatusPill tone="info">Default</StatusPill> : null}
            </button>
          ))}
          {!agents.length ? (
            <p className="px-4 py-6 text-sm text-text-soft">
              No agents yet — create one.
            </p>
          ) : null}
        </div>

        <div className="card space-y-4 p-6">
          {selected ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold">{selected.name}</h2>
                <StatusPill tone={selected.is_active ? "success" : "muted"}>
                  {selected.is_active ? "Active" : "Inactive"}
                </StatusPill>
                {published ? (
                  <StatusPill tone="info">
                    Published v{published.version_number}
                  </StatusPill>
                ) : (
                  <StatusPill tone="muted">Not published</StatusPill>
                )}
                {draft?.status === "draft" ? (
                  <StatusPill tone="warn">
                    Draft v{draft.version_number}
                  </StatusPill>
                ) : null}
                {!selected.is_default ? (
                  <button
                    type="button"
                    className="text-xs font-semibold text-primary"
                    onClick={() =>
                      void updateAgent(selected.id, { is_default: true }).then(
                        load,
                      )
                    }
                  >
                    Make default
                  </button>
                ) : null}
                <button
                  type="button"
                  className="ml-auto text-xs font-semibold text-red-600"
                  onClick={() =>
                    void deleteAgent(selected.id)
                      .then(load)
                      .catch((err) =>
                        setError(errMessage(err, "Delete failed")),
                      )
                  }
                >
                  Delete
                </button>
              </div>

              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">Name</span>
                <input
                  className="w-full rounded-xl border border-line px-3 py-2"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">
                  Execution mode
                </span>
                <select
                  className="w-full rounded-xl border border-line px-3 py-2"
                  value={executionMode}
                  onChange={(e) =>
                    setExecutionMode(e.target.value as AgentExecutionMode)
                  }
                >
                  {EXECUTION_MODES.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
                <span className="text-xs text-text-soft">
                  {
                    EXECUTION_MODES.find((m) => m.value === executionMode)
                      ?.hint
                  }
                </span>
              </label>
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">Locale</span>
                <input
                  className="w-full rounded-xl border border-line px-3 py-2"
                  value={locale}
                  onChange={(e) => setLocale(e.target.value)}
                  placeholder="en, hi, en-IN…"
                />
              </label>
              {(executionMode === "flow" || executionMode === "hybrid") && (
                <label className="block space-y-1 text-sm">
                  <span className="font-medium text-text-muted">
                    Flow config (JSON)
                  </span>
                  <textarea
                    className="min-h-36 w-full rounded-xl border border-line px-3 py-2 font-mono text-xs"
                    value={flowConfig}
                    onChange={(e) => setFlowConfig(e.target.value)}
                    spellCheck={false}
                  />
                  <span className="text-xs text-text-soft">
                    Keyword steps with match/reply. Hybrid falls through to AI
                    when unmatched.
                  </span>
                </label>
              )}
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">Voice</span>
                <select
                  className="w-full rounded-xl border border-line px-3 py-2"
                  value={voice}
                  onChange={(e) => setVoice(e.target.value)}
                >
                  {[
                    "alloy",
                    "ash",
                    "ballad",
                    "coral",
                    "echo",
                    "sage",
                    "shimmer",
                    "verse",
                  ].map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">Greeting</span>
                <textarea
                  className="min-h-20 w-full rounded-xl border border-line px-3 py-2"
                  value={greeting}
                  onChange={(e) => setGreeting(e.target.value)}
                />
              </label>
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">System prompt</span>
                <textarea
                  className="min-h-40 w-full rounded-xl border border-line px-3 py-2 font-mono text-xs"
                  value={systemPrompt}
                  onChange={(e) => setSystemPrompt(e.target.value)}
                />
              </label>
              <label className="block space-y-1 text-sm">
                <span className="font-medium text-text-muted">Change note</span>
                <input
                  className="w-full rounded-xl border border-line px-3 py-2"
                  value={changeNote}
                  onChange={(e) => setChangeNote(e.target.value)}
                  placeholder="What changed in this draft?"
                />
              </label>

              <div>
                <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-text-soft">
                  Channels
                </h3>
                <div className="flex flex-wrap gap-4 text-sm">
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={channelVoice}
                      onChange={(e) => setChannelVoice(e.target.checked)}
                    />
                    Voice
                  </label>
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={channelWhatsapp}
                      onChange={(e) => setChannelWhatsapp(e.target.checked)}
                    />
                    WhatsApp
                  </label>
                </div>
                {channels.length ? (
                  <p className="mt-2 text-xs text-text-soft">
                    Linked:{" "}
                    {channels
                      .map(
                        (c) =>
                          `${c.channel}${c.is_primary ? " (primary)" : ""}`,
                      )
                      .join(", ")}
                  </p>
                ) : null}
              </div>

              <div>
                <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-text-soft">
                  Tool bindings
                </h3>
                <div className="space-y-2">
                  {(toolsCatalog.length
                    ? toolsCatalog
                    : Object.keys(enabledTools).map((name) => ({
                        name,
                        description: undefined,
                      }))
                  ).map((tool) => (
                    <label
                      key={tool.name}
                      className="flex items-start gap-3 rounded-xl border border-line px-3 py-2 text-sm"
                    >
                      <input
                        type="checkbox"
                        className="mt-1"
                        checked={Boolean(enabledTools[tool.name])}
                        onChange={(e) =>
                          setEnabledTools((prev) => ({
                            ...prev,
                            [tool.name]: e.target.checked,
                          }))
                        }
                      />
                      <span>
                        <code className="font-mono text-xs text-primary">
                          {tool.name}
                        </code>
                        {tool.description ? (
                          <span className="mt-0.5 block text-xs text-text-soft">
                            {tool.description}
                          </span>
                        ) : null}
                      </span>
                    </label>
                  ))}
                </div>
                {bindings.length ? (
                  <p className="mt-2 text-xs text-text-soft">
                    Draft bindings:{" "}
                    {bindings
                      .map((b) => `${b.tool_name}${b.enabled ? "" : " (off)"}`)
                      .join(", ")}
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onSaveDraft()}
                  className="rounded-xl border border-line px-4 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  Save draft
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onPublish()}
                  className="rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                >
                  Publish
                </button>
              </div>

              {versions.length ? (
                <div>
                  <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-text-soft">
                    Versions
                  </h3>
                  <ul className="divide-y divide-line rounded-xl border border-line text-sm">
                    {versions.map((v) => (
                      <li
                        key={v.id}
                        className="flex items-center justify-between px-3 py-2"
                      >
                        <span>
                          v{v.version_number}
                          {v.change_note ? ` — ${v.change_note}` : ""}
                        </span>
                        <StatusPill
                          tone={
                            v.status === "published"
                              ? "success"
                              : v.status === "draft"
                                ? "warn"
                                : "muted"
                          }
                        >
                          {v.status}
                        </StatusPill>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-text-muted">
              Create an agent to edit versioned prompts used on inbound calls.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
