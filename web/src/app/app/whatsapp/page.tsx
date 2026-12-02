"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import { getWhatsAppHealth, type WhatsAppHealth } from "@/lib/api/tenants";
import {
  getConversationMessages,
  listConversations,
  listWhatsAppTemplates,
  sendWhatsAppTemplate,
  sendWhatsAppText,
  type ConversationItem,
  type ConversationMessage,
  type WhatsAppTemplateItem,
} from "@/lib/api/whatsapp";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function isForbidden(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403;
}

function displayName(c: ConversationItem): string {
  return c.contact_name?.trim() || c.customer_phone || "Unknown";
}

function formatTime(iso: string | null): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

/** Digits only; keep leading country code as typed. */
function normalizePhone(raw: string): string {
  return raw.replace(/[^\d]/g, "");
}

export default function WhatsAppPage() {
  const { ready, tenantId, tenants } = useAuth();
  const tenantLabel =
    tenants.find((t) => t.id === tenantId)?.name ?? tenantId ?? "—";

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [composing, setComposing] = useState(false);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [selectedMeta, setSelectedMeta] = useState<{
    customer_phone: string;
    contact_name: string | null;
    status: string;
  } | null>(null);

  const [loadingList, setLoadingList] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  const [threadError, setThreadError] = useState<string | null>(null);
  const [canSend, setCanSend] = useState(true);

  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [sendOk, setSendOk] = useState<string | null>(null);

  const [composeTo, setComposeTo] = useState("");
  const [composeType, setComposeType] = useState<"text" | "template">("text");
  const [composeBody, setComposeBody] = useState("");
  const [composeTemplate, setComposeTemplate] = useState("hello_world");
  const [composeLang, setComposeLang] = useState("en_US");
  const [templates, setTemplates] = useState<WhatsAppTemplateItem[]>([]);
  const [composeSending, setComposeSending] = useState(false);
  const [composeError, setComposeError] = useState<string | null>(null);
  const [composeOk, setComposeOk] = useState<string | null>(null);
  const [waHealth, setWaHealth] = useState<WhatsAppHealth["whatsapp"] | null>(
    null,
  );

  useEffect(() => {
    void getWhatsAppHealth()
      .then((h) => setWaHealth(h.whatsapp ?? null))
      .catch(() => setWaHealth(null));
  }, []);

  const openCompose = useCallback(() => {
    setComposing(true);
    setSelectedId(null);
    setSelectedMeta(null);
    setMessages([]);
    setSendError(null);
    setSendOk(null);
    setComposeError(null);
    setComposeOk(null);
  }, []);

  const selectConversation = useCallback((id: string) => {
    setComposing(false);
    setSelectedId(id);
    setComposeError(null);
    setComposeOk(null);
  }, []);

  const loadList = useCallback(
    async (opts?: {
      preferPhone?: string;
      preferConversationId?: string;
      keepSelection?: boolean;
      openComposeIfEmpty?: boolean;
    }) => {
      setLoadingList(true);
      setListError(null);
      try {
        const body = await listConversations();
        const items = body.items ?? [];
        setConversations(items);

        if (opts?.preferConversationId) {
          const byId = items.find((c) => c.id === opts.preferConversationId);
          if (byId) {
            setComposing(false);
            setSelectedId(byId.id);
            return;
          }
        }

        if (opts?.preferPhone) {
          const match = items.find(
            (c) =>
              normalizePhone(c.customer_phone) ===
              normalizePhone(opts.preferPhone!),
          );
          if (match) {
            setComposing(false);
            setSelectedId(match.id);
            return;
          }
          // Still no thread for that phone — stay on compose.
          setComposing(true);
          setSelectedId(null);
          return;
        }

        if (opts?.keepSelection) {
          return;
        }

        if (items.length === 0 && opts?.openComposeIfEmpty !== false) {
          setComposing(true);
          setSelectedId(null);
          return;
        }

        setSelectedId((prev) => {
          if (prev && items.some((c) => c.id === prev)) return prev;
          return items[0]?.id ?? null;
        });
        if (items.length > 0) setComposing(false);
      } catch (err) {
        setConversations([]);
        setSelectedId(null);
        setComposing(true);
        if (isForbidden(err)) {
          setListError("You need whatsapp.read to view conversations.");
        } else {
          setListError(errMessage(err, "Failed to load conversations"));
        }
      } finally {
        setLoadingList(false);
      }
    },
    [],
  );

  const loadThread = useCallback(
    async (conversationId: string, opts?: { quiet?: boolean }) => {
      if (!opts?.quiet) {
        setLoadingThread(true);
        setThreadError(null);
        setSendError(null);
        setSendOk(null);
      }
      try {
        const body = await getConversationMessages(conversationId);
        setSelectedMeta(body.conversation);
        setMessages(body.messages ?? []);
      } catch (err) {
        if (opts?.quiet) return;
        setSelectedMeta(null);
        setMessages([]);
        if (isForbidden(err)) {
          setThreadError("You need whatsapp.read to view this thread.");
        } else {
          setThreadError(errMessage(err, "Failed to load messages"));
        }
      } finally {
        if (!opts?.quiet) setLoadingThread(false);
      }
    },
    [],
  );

  useEffect(() => {
    if (!ready) return;
    if (!tenantId) {
      setLoadingList(false);
      setListError("Select a tenant to view WhatsApp inbox.");
      setConversations([]);
      setSelectedId(null);
      setMessages([]);
      setSelectedMeta(null);
      setComposing(false);
      return;
    }
    void loadList({ openComposeIfEmpty: true });
    void listWhatsAppTemplates()
      .then((body) => {
        const items = (body.items ?? []).filter((t) => t.name);
        setTemplates(items);
        const approved = items.find(
          (t) => (t.status || "").toUpperCase() === "APPROVED",
        );
        if (approved?.name) {
          setComposeTemplate(approved.name);
          if (approved.language) setComposeLang(approved.language);
        }
      })
      .catch(() => setTemplates([]));
  }, [ready, tenantId, loadList]);

  useEffect(() => {
    if (composing || !selectedId) {
      if (!selectedId) {
        setMessages([]);
        setSelectedMeta(null);
      }
      return;
    }
    void loadThread(selectedId);
  }, [selectedId, composing, loadThread]);

  // Poll inbox so Meta webhook replies appear without manual Refresh.
  useEffect(() => {
    if (!ready || !tenantId || composing || !selectedId) return;
    const id = window.setInterval(() => {
      void loadList({ keepSelection: true });
      void loadThread(selectedId, { quiet: true });
    }, 5000);
    return () => window.clearInterval(id);
  }, [ready, tenantId, composing, selectedId, loadList, loadThread]);

  async function onSendReply(e: FormEvent) {
    e.preventDefault();
    if (!canSend || !selectedMeta || !draft.trim()) return;
    const body = draft.trim();
    setSending(true);
    setSendError(null);
    setSendOk(null);
    try {
      await sendWhatsAppText(selectedMeta.customer_phone, body);
      setDraft("");
      setSendOk("Sent");
      setMessages((prev) => [
        ...prev,
        {
          id: `local-${Date.now()}`,
          direction: "outbound",
          from_phone: null,
          to_phone: selectedMeta.customer_phone,
          message_type: "text",
          body,
          status: "sent",
          wa_message_id: null,
          created_at: new Date().toISOString(),
        },
      ]);
      void loadList({ keepSelection: true });
    } catch (err) {
      if (isForbidden(err)) {
        setCanSend(false);
        setSendError("You need whatsapp.send to send messages.");
      } else {
        setSendError(errMessage(err, "Send failed"));
      }
    } finally {
      setSending(false);
    }
  }

  async function onSendNew(e: FormEvent) {
    e.preventDefault();
    if (!canSend) return;
    const to = normalizePhone(composeTo);
    if (!to) {
      setComposeError("Enter a phone number with country code (digits only).");
      return;
    }
    if (composeType === "text" && !composeBody.trim()) {
      setComposeError("Message body is required for text.");
      return;
    }
    if (composeType === "template" && !composeTemplate.trim()) {
      setComposeError("Template name is required.");
      return;
    }

    setComposeSending(true);
    setComposeError(null);
    setComposeOk(null);
    try {
      const sent =
        composeType === "text"
          ? await sendWhatsAppText(to, composeBody.trim())
          : await sendWhatsAppTemplate(to, {
              templateName: composeTemplate.trim(),
              languageCode: composeLang.trim() || "en_US",
            });
      if (composeType === "text") setComposeBody("");
      setComposeOk(
        composeType === "text" ? `Text sent to ${to}` : `Template sent to ${to}`,
      );
      await loadList({
        preferConversationId: sent.conversation_id,
        preferPhone: to,
      });
    } catch (err) {
      if (isForbidden(err)) {
        setCanSend(false);
        setComposeError("You need whatsapp.send to send messages.");
      } else {
        setComposeError(errMessage(err, "Send failed"));
      }
    } finally {
      setComposeSending(false);
    }
  }

  const showInbox = !listError || conversations.length > 0;

  return (
    <div>
      <PageHeader
        title="WhatsApp"
        description={`Inbox for ${tenantLabel}. Start a new chat or reply in a thread.`}
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={openCompose}
              disabled={!tenantId || !canSend}
              className="inline-flex h-10 items-center rounded-full bg-primary px-4 text-sm font-bold text-white disabled:opacity-60"
            >
              New message
            </button>
            <button
              type="button"
              onClick={() => {
                void loadList({ keepSelection: true });
                if (selectedId) void loadThread(selectedId);
              }}
              disabled={loadingList || !tenantId}
              className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold disabled:opacity-60"
            >
              Refresh
            </button>
          </div>
        }
      />

      <p className="mb-4 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-900">
        User replies only appear after Meta posts to your webhook. Point the app
        callback to{" "}
        <code className="font-mono">
          https://&lt;your-ngrok&gt;/webhooks/whatsapp
        </code>
        , subscribe to <strong>messages</strong>, then reply again from WhatsApp.
        Configure verify token / app secret in{" "}
        <strong>Settings → WhatsApp account</strong> or platform env.
      </p>
      {waHealth ? (
        <div className="mb-4 flex flex-wrap gap-2 text-xs">
          <StatusPill tone={waHealth.openai_configured ? "success" : "warn"}>
            OpenAI {waHealth.openai_configured ? "ok" : "missing"}
          </StatusPill>
          <StatusPill
            tone={waHealth.verify_token_configured ? "success" : "warn"}
          >
            Verify {waHealth.verify_token_configured ? "ok" : "missing"}
          </StatusPill>
          <StatusPill
            tone={waHealth.app_secret_configured ? "success" : "warn"}
          >
            App secret {waHealth.app_secret_configured ? "ok" : "missing"}
          </StatusPill>
          <StatusPill tone={waHealth.auto_reply_env ? "info" : "muted"}>
            Env auto-reply {waHealth.auto_reply_env ? "on" : "off"}
          </StatusPill>
          <StatusPill tone="info">
            Linked accounts {waHealth.linked_accounts}
          </StatusPill>
        </div>
      ) : null}

      {!ready || (loadingList && conversations.length === 0 && !composing) ? (
        <p className="text-sm text-text-muted">Loading conversations…</p>
      ) : listError && conversations.length === 0 && !composing ? (
        <p className="rounded-2xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {listError}
        </p>
      ) : showInbox ? (
        <div className="grid min-h-[520px] gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
          <aside className="card flex max-h-[70vh] flex-col overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-4 py-3">
              <h2 className="text-sm font-bold">Conversations</h2>
              <StatusPill tone="info">{conversations.length}</StatusPill>
            </div>
            <ul className="min-h-0 flex-1 overflow-y-auto">
              <li>
                <button
                  type="button"
                  onClick={openCompose}
                  className={`flex w-full items-center gap-2 border-b border-line px-4 py-3 text-left text-sm font-bold transition ${
                    composing ? "bg-sky-50 text-sky-800" : "text-text hover:bg-bg-muted/50"
                  }`}
                >
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-xs text-white">
                    +
                  </span>
                  New message
                </button>
              </li>
              {conversations.length === 0 ? (
                <li className="px-4 py-6 text-sm text-text-muted">
                  No conversations yet. Use New message, or wait for inbound traffic.
                </li>
              ) : (
                conversations.map((c) => {
                  const active = !composing && c.id === selectedId;
                  return (
                    <li key={c.id}>
                      <button
                        type="button"
                        onClick={() => selectConversation(c.id)}
                        className={`flex w-full flex-col gap-0.5 border-b border-line px-4 py-3 text-left transition ${
                          active ? "bg-sky-50" : "hover:bg-bg-muted/50"
                        }`}
                      >
                        <span className="truncate text-sm font-bold text-text">
                          {displayName(c)}
                        </span>
                        <span className="truncate font-mono text-[11px] text-text-muted">
                          {c.customer_phone}
                        </span>
                        <span className="text-[11px] text-text-soft">
                          {formatTime(c.last_message_at) || c.status}
                        </span>
                      </button>
                    </li>
                  );
                })
              )}
            </ul>
          </aside>

          <section className="card flex max-h-[70vh] flex-col overflow-hidden">
            {composing ? (
              <>
                <div className="border-b border-line px-4 py-3">
                  <div className="text-sm font-bold">New message</div>
                  <p className="mt-0.5 text-xs text-text-soft">
                    Use <strong>template</strong> for first contact;{" "}
                    <strong>text</strong> only works inside Meta’s 24h window.
                  </p>
                </div>

                <form
                  onSubmit={onSendNew}
                  className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4"
                >
                  <label className="block text-sm font-semibold text-text">
                    To (WhatsApp number)
                    <input
                      value={composeTo}
                      onChange={(e) => setComposeTo(e.target.value)}
                      placeholder="9198XXXXXXXX"
                      inputMode="tel"
                      required
                      className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 font-mono text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
                    />
                  </label>

                  <fieldset className="space-y-2">
                    <legend className="text-sm font-semibold text-text">Type</legend>
                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          ["text", "Text"],
                          ["template", "Template"],
                        ] as const
                      ).map(([value, label]) => (
                        <button
                          key={value}
                          type="button"
                          onClick={() => setComposeType(value)}
                          className={`rounded-full border px-3 py-1.5 text-xs font-bold ${
                            composeType === value
                              ? "border-sky-300 bg-sky-50 text-sky-800"
                              : "border-line bg-white text-text-muted"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  {composeType === "text" ? (
                    <label className="block text-sm font-semibold text-text">
                      Message
                      <textarea
                        value={composeBody}
                        onChange={(e) => setComposeBody(e.target.value)}
                        rows={5}
                        required
                        placeholder="Hello…"
                        className="mt-1.5 w-full resize-y rounded-2xl border border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
                      />
                    </label>
                  ) : (
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="block text-sm font-semibold text-text sm:col-span-2">
                        Template
                        {templates.length > 0 ? (
                          <select
                            value={`${composeTemplate}::${composeLang}`}
                            onChange={(e) => {
                              const [name, lang] = e.target.value.split("::");
                              setComposeTemplate(name || "");
                              setComposeLang(lang || "en_US");
                            }}
                            className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300"
                          >
                            {templates.map((t) => (
                              <option
                                key={`${t.name}-${t.language}-${t.id}`}
                                value={`${t.name}::${t.language || "en_US"}`}
                              >
                                {t.name} ({t.language || "?"}) · {t.status || "?"}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            value={composeTemplate}
                            onChange={(e) => setComposeTemplate(e.target.value)}
                            required
                            placeholder="approved_template_name"
                            className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300"
                          />
                        )}
                      </label>
                      <label className="block text-sm font-semibold text-text">
                        Language
                        <input
                          value={composeLang}
                          onChange={(e) => setComposeLang(e.target.value)}
                          className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300"
                        />
                      </label>
                    </div>
                  )}

                  {composeError ? (
                    <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
                      {composeError}
                    </p>
                  ) : null}
                  {composeOk ? (
                    <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700">
                      {composeOk}
                    </p>
                  ) : null}

                  {!canSend ? (
                    <p className="text-xs text-text-soft">
                      Sending requires{" "}
                      <code className="font-mono">whatsapp.send</code>.
                    </p>
                  ) : (
                    <button
                      type="submit"
                      disabled={composeSending}
                      className="h-11 w-full rounded-full bg-primary text-sm font-bold text-white disabled:opacity-60 sm:w-auto sm:px-6"
                    >
                      {composeSending ? "Sending…" : "Send"}
                    </button>
                  )}
                </form>
              </>
            ) : !selectedId ? (
              <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center">
                <p className="text-sm text-text-muted">Select a conversation</p>
                <button
                  type="button"
                  onClick={openCompose}
                  className="h-10 rounded-2xl border border-line bg-white px-4 text-sm font-bold"
                >
                  Or start a new message
                </button>
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-bold">
                      {selectedMeta?.contact_name?.trim() ||
                        selectedMeta?.customer_phone ||
                        "Thread"}
                    </div>
                    <div className="truncate font-mono text-xs text-text-muted">
                      {selectedMeta?.customer_phone}
                    </div>
                  </div>
                  {selectedMeta ? (
                    <StatusPill
                      tone={selectedMeta.status === "open" ? "success" : "muted"}
                    >
                      {selectedMeta.status}
                    </StatusPill>
                  ) : null}
                </div>

                <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4">
                  {loadingThread ? (
                    <p className="text-sm text-text-muted">Loading messages…</p>
                  ) : threadError ? (
                    <p className="rounded-2xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
                      {threadError}
                    </p>
                  ) : messages.length === 0 ? (
                    <p className="text-sm text-text-muted">No messages in this thread.</p>
                  ) : (
                    messages.map((m) => {
                      const outbound = m.direction === "outbound";
                      return (
                        <div
                          key={m.id}
                          className={`flex ${outbound ? "justify-end" : "justify-start"}`}
                        >
                          <div
                            className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm ${
                              outbound
                                ? "bg-primary text-white"
                                : "border border-line bg-bg-muted text-text"
                            }`}
                          >
                            <p className="whitespace-pre-wrap break-words">
                              {m.body || `(${m.message_type || "message"})`}
                            </p>
                            <div
                              className={`mt-1 text-[10px] ${
                                outbound ? "text-white/80" : "text-text-soft"
                              }`}
                            >
                              {formatTime(m.created_at)}
                              {m.status ? ` · ${m.status}` : ""}
                            </div>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                <form
                  onSubmit={onSendReply}
                  className="space-y-2 border-t border-line px-4 py-3"
                >
                  {sendError ? (
                    <p className="rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
                      {sendError}
                    </p>
                  ) : null}
                  {sendOk ? (
                    <p className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700">
                      {sendOk}
                    </p>
                  ) : null}
                  {canSend ? (
                    <div className="flex gap-2">
                      <input
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                        placeholder="Type a reply…"
                        disabled={sending || !selectedMeta}
                        className="h-11 flex-1 rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)] disabled:opacity-60"
                      />
                      <button
                        type="submit"
                        disabled={sending || !draft.trim() || !selectedMeta}
                        className="h-11 shrink-0 rounded-full bg-primary px-5 text-sm font-bold text-white disabled:opacity-60"
                      >
                        {sending ? "Sending…" : "Send"}
                      </button>
                    </div>
                  ) : (
                    <p className="text-xs text-text-soft">
                      Sending requires{" "}
                      <code className="font-mono">whatsapp.send</code>.
                    </p>
                  )}
                </form>
              </>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
