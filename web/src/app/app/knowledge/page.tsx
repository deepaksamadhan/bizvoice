"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createKnowledgeSource,
  deleteKnowledge,
  deleteKnowledgeSource,
  ingestKnowledgeSource,
  ingestKnowledgeUrl,
  listKnowledge,
  listKnowledgeSources,
  searchKnowledge,
  type KnowledgeItem,
  type KnowledgeSourceItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

type DraftDoc = { id: string; title: string; text: string };

let draftSeq = 0;

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

/** Local draft keys only — avoid crypto.randomUUID during prerender. */
function newDraft(): DraftDoc {
  draftSeq += 1;
  return {
    id: `d-${draftSeq}`,
    title: "",
    text: "",
  };
}

export default function KnowledgePage() {
  const { ready, tenantId } = useAuth();
  const [sources, setSources] = useState<KnowledgeSourceItem[]>([]);
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [items, setItems] = useState<KnowledgeItem[]>([]);
  const [newSourceName, setNewSourceName] = useState("");
  const [newSourceType, setNewSourceType] = useState("faq");
  const [drafts, setDrafts] = useState<DraftDoc[]>(() => [
    { id: "d-0", title: "", text: "" },
  ]);
  const [replaceAll, setReplaceAll] = useState(false);
  const [pageUrl, setPageUrl] = useState("");
  const [pageTitle, setPageTitle] = useState("");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<
    { title: string; content: string; source?: string }[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const src = await listKnowledgeSources();
      const sourceItems = src.items ?? [];
      setSources(sourceItems);
      setSelectedSourceId((prev) => {
        if (prev && sourceItems.some((s) => s.id === prev)) return prev;
        return sourceItems[0]?.id ?? null;
      });
    } catch (err) {
      setSources([]);
      setError(errMessage(err, "Failed to load knowledge sources"));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadChunks = useCallback(async (sourceId: string | null) => {
    try {
      const body = await listKnowledge(sourceId || undefined);
      setItems(body.items ?? []);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load chunks"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void loadChunks(selectedSourceId);
  }, [ready, tenantId, selectedSourceId, loadChunks]);

  async function onCreateSource() {
    if (!newSourceName.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createKnowledgeSource({
        name: newSourceName.trim(),
        source_type: newSourceType,
      });
      setNewSourceName("");
      await load();
      setSelectedSourceId(created.id);
    } catch (err) {
      setError(errMessage(err, "Create source failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onIngest() {
    if (!selectedSourceId) return;
    const documents = drafts
      .map((d) => ({
        title: d.title.trim(),
        text: d.text.trim(),
      }))
      .filter((d) => d.title && d.text);
    if (!documents.length) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await ingestKnowledgeSource(
        selectedSourceId,
        documents,
        replaceAll,
      );
      setDrafts([newDraft()]);
      setNotice(
        replaceAll
          ? `Replaced source with ${result.count} new chunk(s).`
          : `Added ${result.count} chunk(s) to this source.`,
      );
      await load();
      await loadChunks(selectedSourceId);
    } catch (err) {
      setError(errMessage(err, "Ingest failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onIngestUrl() {
    if (!selectedSourceId || !pageUrl.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await ingestKnowledgeUrl(selectedSourceId, {
        url: pageUrl.trim(),
        title: pageTitle.trim() || undefined,
        replace: replaceAll,
      });
      setPageUrl("");
      setPageTitle("");
      setNotice(
        `Fetched “${result.title ?? "page"}” → ${result.count} chunk(s)${
          replaceAll ? " (replaced source)" : " (appended)"
        }.`,
      );
      await load();
      await loadChunks(selectedSourceId);
    } catch (err) {
      setError(errMessage(err, "URL ingest failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onSearch() {
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const body = await searchKnowledge(
        query.trim(),
        5,
        selectedSourceId ? [selectedSourceId] : undefined,
      );
      setHits(body.hits ?? []);
    } catch (err) {
      setHits([]);
      setError(errMessage(err, "Search failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: string) {
    setBusy(true);
    try {
      await deleteKnowledge(id);
      await load();
      await loadChunks(selectedSourceId);
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteSource(id: string) {
    setBusy(true);
    try {
      await deleteKnowledgeSource(id);
      await load();
    } catch (err) {
      setError(errMessage(err, "Delete source failed"));
    } finally {
      setBusy(false);
    }
  }

  const selected = sources.find((s) => s.id === selectedSourceId) ?? null;
  const readyDocs = drafts.filter((d) => d.title.trim() && d.text.trim()).length;
  const lastUrl =
    selected?.metadata &&
    typeof selected.metadata === "object" &&
    selected.metadata !== null &&
    "last_url" in selected.metadata
      ? String((selected.metadata as { last_url?: string }).last_url ?? "")
      : "";

  return (
    <div>
      <PageHeader
        title="Knowledge"
        description="Dynamic sources — append docs, fetch URLs, embed into pgvector for voice search_knowledge."
      />
      {error ? (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {notice}
        </p>
      ) : null}

      <div className="mb-6 grid gap-4 lg:grid-cols-[240px_1fr]">
        <div className="card overflow-hidden">
          <div className="border-b border-line px-4 py-3 text-xs font-semibold uppercase tracking-wide text-text-soft">
            Sources
          </div>
          <div className="divide-y divide-line">
            {sources.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setSelectedSourceId(s.id)}
                className={`flex w-full items-center justify-between px-4 py-3 text-left text-sm ${
                  s.id === selectedSourceId ? "bg-bg-muted font-semibold" : ""
                }`}
              >
                <span className="min-w-0 truncate">
                  {s.name}
                  <span className="mt-0.5 block text-[11px] font-normal text-text-soft">
                    {s.source_type}
                  </span>
                </span>
                <StatusPill tone="muted">{s.chunk_count ?? 0}</StatusPill>
              </button>
            ))}
            {!sources.length && !loading ? (
              <p className="px-4 py-6 text-sm text-text-soft">
                No sources yet — create one.
              </p>
            ) : null}
          </div>
          <div className="space-y-2 border-t border-line p-3">
            <input
              className="w-full rounded-xl border border-line px-3 py-2 text-sm"
              placeholder="New source name"
              value={newSourceName}
              onChange={(e) => setNewSourceName(e.target.value)}
            />
            <select
              className="w-full rounded-xl border border-line px-3 py-2 text-sm"
              value={newSourceType}
              onChange={(e) => setNewSourceType(e.target.value)}
            >
              <option value="faq">faq</option>
              <option value="sop">sop</option>
              <option value="policy">policy</option>
              <option value="document">document</option>
              <option value="website">website</option>
            </select>
            <button
              type="button"
              disabled={busy || !newSourceName.trim()}
              onClick={() => void onCreateSource()}
              className="w-full rounded-xl border border-line px-3 py-2 text-sm font-semibold disabled:opacity-50"
            >
              Add source
            </button>
          </div>
        </div>

        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card space-y-3 p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold uppercase tracking-wide text-text-soft">
                  Ingest into {selected?.name ?? "source"}
                </h2>
                {selected ? (
                  <button
                    type="button"
                    className="text-xs font-semibold text-red-600"
                    disabled={busy}
                    onClick={() => void onDeleteSource(selected.id)}
                  >
                    Delete source
                  </button>
                ) : null}
              </div>

              <label className="flex items-center gap-2 text-sm text-text-muted">
                <input
                  type="checkbox"
                  checked={replaceAll}
                  onChange={(e) => setReplaceAll(e.target.checked)}
                />
                Replace all existing chunks (instead of append)
              </label>

              <div className="space-y-3">
                {drafts.map((draft, index) => (
                  <div
                    key={draft.id}
                    className="space-y-2 rounded-xl border border-line bg-bg-muted/40 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-text-soft">
                        Document {index + 1}
                      </span>
                      {drafts.length > 1 ? (
                        <button
                          type="button"
                          className="text-xs font-semibold text-red-600"
                          disabled={busy}
                          onClick={() =>
                            setDrafts((prev) =>
                              prev.filter((d) => d.id !== draft.id),
                            )
                          }
                        >
                          Remove
                        </button>
                      ) : null}
                    </div>
                    <input
                      className="w-full rounded-xl border border-line bg-white px-3 py-2 text-sm"
                      placeholder="Title"
                      value={draft.title}
                      onChange={(e) =>
                        setDrafts((prev) =>
                          prev.map((d) =>
                            d.id === draft.id
                              ? { ...d, title: e.target.value }
                              : d,
                          ),
                        )
                      }
                    />
                    <textarea
                      className="min-h-24 w-full rounded-xl border border-line bg-white px-3 py-2 text-sm"
                      placeholder="Content…"
                      value={draft.text}
                      onChange={(e) =>
                        setDrafts((prev) =>
                          prev.map((d) =>
                            d.id === draft.id
                              ? { ...d, text: e.target.value }
                              : d,
                          ),
                        )
                      }
                    />
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => setDrafts((prev) => [...prev, newDraft()])}
                  className="rounded-xl border border-line px-3 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  + Another document
                </button>
                <button
                  type="button"
                  disabled={busy || !selectedSourceId || readyDocs === 0}
                  onClick={() => void onIngest()}
                  className="rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                >
                  {replaceAll ? "Replace & embed" : "Add & embed"}
                </button>
              </div>
              <p className="text-xs text-text-soft">
                Default is append — new docs stack onto the source without wiping
                existing chunks. Voice RAG picks them up on the next search.
              </p>

              <div className="border-t border-line pt-3 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-text-soft">
                  Fetch from URL
                </h3>
                <input
                  className="w-full rounded-xl border border-line bg-white px-3 py-2 text-sm"
                  placeholder="https://example.com/scheme-page"
                  value={pageUrl}
                  onChange={(e) => setPageUrl(e.target.value)}
                />
                <input
                  className="w-full rounded-xl border border-line bg-white px-3 py-2 text-sm"
                  placeholder="Optional title override"
                  value={pageTitle}
                  onChange={(e) => setPageTitle(e.target.value)}
                />
                <button
                  type="button"
                  disabled={busy || !selectedSourceId || !pageUrl.trim()}
                  onClick={() => void onIngestUrl()}
                  className="rounded-xl border border-line px-4 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  Fetch, chunk &amp; embed
                </button>
                {lastUrl ? (
                  <p className="truncate text-xs text-text-soft">
                    Last fetched: {lastUrl}
                  </p>
                ) : null}
              </div>
            </div>

            <div className="card space-y-3 p-5">
              <h2 className="text-sm font-semibold uppercase tracking-wide text-text-soft">
                Test search
              </h2>
              <div className="flex gap-2">
                <input
                  className="flex-1 rounded-xl border border-line bg-white px-3 py-2 text-sm"
                  placeholder="What documents do I need?"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                <button
                  type="button"
                  disabled={busy || !query.trim()}
                  onClick={() => void onSearch()}
                  className="rounded-xl border border-line px-4 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  Search
                </button>
              </div>
              <p className="text-xs text-text-soft">
                Scoped to the selected source when one is selected.
              </p>
              <ul className="space-y-2 text-sm">
                {hits.map((h, i) => (
                  <li key={`${h.title}-${i}`} className="rounded-lg bg-bg-muted p-3">
                    <div className="font-medium">{h.title}</div>
                    <p className="mt-1 text-text-muted">{h.content}</p>
                  </li>
                ))}
                {!hits.length ? (
                  <li className="text-text-soft">No hits yet — run a search.</li>
                ) : null}
              </ul>
            </div>
          </div>

          <div className="card overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line bg-bg-muted text-xs uppercase tracking-[0.08em] text-text-soft">
                <tr>
                  <th className="px-4 py-3 font-semibold">Title</th>
                  <th className="px-4 py-3 font-semibold">Source</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold" />
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-text-soft">
                      Loading…
                    </td>
                  </tr>
                ) : null}
                {!loading && !items.length ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-text-soft">
                      No chunks yet. Add documents or fetch a URL into the
                      selected source.
                    </td>
                  </tr>
                ) : null}
                {items.map((row) => (
                  <tr key={row.id} className="border-b border-line last:border-0">
                    <td className="px-4 py-3 font-medium">{row.title}</td>
                    <td className="px-4 py-3 text-text-muted">{row.source}</td>
                    <td className="px-4 py-3">
                      <StatusPill tone={row.has_embedding ? "success" : "warn"}>
                        {row.has_embedding ? "Embedded" : "Missing vector"}
                      </StatusPill>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        className="text-xs font-semibold text-red-600"
                        disabled={busy}
                        onClick={() => void onDelete(row.id)}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
