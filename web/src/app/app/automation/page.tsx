"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Paperclip, Send, Sparkles, X } from "lucide-react";
import { AutomationShell } from "@/components/automation/AutomationShell";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  dismissRecommendation,
  generateAutomation,
  getAutomationOverview,
  type AutomationOverview,
  type AutomationProposal,
  type ClarifyAnswer,
  type ClarifyQuestion,
} from "@/lib/api/automation";
import {
  definitionFromTemplate,
  templateFor,
} from "@/lib/agent-hub/workflowTemplates";
import {
  createWorkflow as createWorkflowApi,
  publishWorkflow,
} from "@/lib/api/workflows";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function MiniBars({
  items,
  emptyLabel,
}: {
  items: { label: string; count: number }[];
  emptyLabel: string;
}) {
  const max = Math.max(1, ...items.map((i) => i.count));
  if (!items.length) {
    return <p className="py-6 text-center text-sm text-text-soft">{emptyLabel}</p>;
  }
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-3">
          <span className="w-28 shrink-0 truncate text-xs text-text-muted">
            {item.label}
          </span>
          <div className="h-2 flex-1 rounded-full bg-bg-muted">
            <div
              className="h-2 rounded-full bg-primary/80"
              style={{ width: `${Math.max(6, (item.count / max) * 100)}%` }}
            />
          </div>
          <span className="w-8 text-right text-xs font-medium text-text">
            {item.count}
          </span>
        </li>
      ))}
    </ul>
  );
}

function AutomationOverviewInner() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const search = useSearchParams();
  const promptRef = useRef<HTMLTextAreaElement>(null);
  const [data, setData] = useState<AutomationOverview | null>(null);
  const [prompt, setPrompt] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);
  const [sessionPrompt, setSessionPrompt] = useState("");
  const [answers, setAnswers] = useState<ClarifyAnswer[]>([]);
  const [refineText, setRefineText] = useState<string | null>(null);
  const [phase, setPhase] = useState<
    "idle" | "analyzing" | "clarify" | "proposal" | "building" | "ready"
  >("idle");
  const [analysisText, setAnalysisText] = useState<string | null>(null);
  const [clarify, setClarify] = useState<{
    question: ClarifyQuestion;
    progress: { current: number; total: number };
  } | null>(null);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [freeText, setFreeText] = useState("");
  const [composer, setComposer] = useState("");
  const [proposal, setProposal] = useState<AutomationProposal | null>(null);
  const [draft, setDraft] = useState<{
    name: string;
    trigger_type: string;
    when: string;
    then: string[];
    href: string;
    id: string;
    clarify_notes: string[];
  } | null>(null);
  const [publishAsked, setPublishAsked] = useState(false);
  const [publishDone, setPublishDone] = useState(false);
  const composerRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const body = await getAutomationOverview();
      setData(body);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load automation overview"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (search.get("focus") === "ai") {
      promptRef.current?.focus();
    }
  }, [search]);

  function resetAssistant() {
    setAssistantOpen(false);
    setSessionPrompt("");
    setAnswers([]);
    setRefineText(null);
    setPhase("idle");
    setAnalysisText(null);
    setClarify(null);
    setSelectedOption(null);
    setFreeText("");
    setComposer("");
    setProposal(null);
    setDraft(null);
    setPublishAsked(false);
    setPublishDone(false);
  }

  async function runGenerate(opts: {
    nextPrompt: string;
    nextAnswers: ClarifyAnswer[];
    skipRemaining?: boolean;
    approve?: boolean;
    refine?: string | null;
  }) {
    const {
      nextPrompt,
      nextAnswers,
      skipRemaining = false,
      approve = false,
      refine = null,
    } = opts;
    setBusy(true);
    setError(null);
    setPhase(approve ? "building" : "analyzing");
    setClarify(null);
    setSelectedOption(null);
    setFreeText("");
    try {
      const res = await generateAutomation(nextPrompt, {
        answers: nextAnswers,
        skip_remaining: skipRemaining,
        approve,
        refine,
      });
      if (res.status === "needs_clarification" && res.question) {
        setPhase("clarify");
        setAnalysisText(res.analysis || null);
        setClarify({
          question: res.question,
          progress: res.progress || { current: 1, total: 1 },
        });
        setProposal(null);
        return;
      }
      if (res.status === "proposal" && res.proposal) {
        setPhase("proposal");
        setAnalysisText(res.analysis || null);
        setProposal(res.proposal);
        setDraft(null);
        return;
      }
      if (res.status === "ready" && res.workflow && res.summary) {
        const href =
          res.workflow.href || `/app/workflows/${res.workflow.id}?generated=1`;
        setPhase("ready");
        setAnalysisText(res.analysis || null);
        setProposal(res.proposal || null);
        setDraft({
          name: res.summary.name,
          trigger_type: res.summary.trigger_type,
          when: res.summary.when || res.summary.trigger_type,
          then: res.summary.then?.length
            ? res.summary.then
            : res.summary.actions,
          href,
          id: res.workflow.id,
          clarify_notes: res.summary.clarify_notes || [],
        });
        setPublishAsked(true);
        setPublishDone(false);
        await load();
        return;
      }
      throw new Error("Unexpected automation response");
    } catch (err) {
      setError(errMessage(err, "Could not generate automation"));
      setPhase(proposal ? "proposal" : clarify ? "clarify" : "idle");
    } finally {
      setBusy(false);
    }
  }

  async function onCreateAutomation() {
    if (!prompt.trim()) return;
    const text = prompt.trim();
    setSessionPrompt(text);
    setAnswers([]);
    setRefineText(null);
    setDraft(null);
    setProposal(null);
    setPublishAsked(false);
    setPublishDone(false);
    setAssistantOpen(true);
    await runGenerate({ nextPrompt: text, nextAnswers: [] });
  }

  async function onSubmitClarify() {
    if (!clarify || !sessionPrompt) return;
    if (!selectedOption && !freeText.trim()) return;
    const next: ClarifyAnswer[] = [
      ...answers,
      {
        question_id: clarify.question.id,
        option_id: selectedOption,
        free_text: freeText.trim() || null,
      },
    ];
    setAnswers(next);
    await runGenerate({
      nextPrompt: sessionPrompt,
      nextAnswers: next,
      refine: refineText,
    });
  }

  async function onSkipClarify() {
    if (!sessionPrompt) return;
    await runGenerate({
      nextPrompt: sessionPrompt,
      nextAnswers: answers,
      skipRemaining: true,
      refine: refineText,
    });
  }

  async function onApproveAndBuild() {
    if (!sessionPrompt) return;
    await runGenerate({
      nextPrompt: sessionPrompt,
      nextAnswers: answers,
      skipRemaining: true,
      approve: true,
      refine: refineText,
    });
  }

  async function onRefineSubmit() {
    if (!sessionPrompt || !composer.trim()) return;
    const nextRefine = composer.trim();
    setRefineText(nextRefine);
    setComposer("");
    await runGenerate({
      nextPrompt: sessionPrompt,
      nextAnswers: answers,
      skipRemaining: true,
      refine: nextRefine,
    });
  }

  async function onPublishChoice(yes: boolean) {
    if (!draft) return;
    if (!yes) {
      setPublishAsked(false);
      return;
    }
    setBusy(true);
    try {
      await publishWorkflow(draft.id);
      setPublishDone(true);
      setPublishAsked(false);
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not publish workflow"));
    } finally {
      setBusy(false);
    }
  }

  async function onTryRecommendation(rec: {
    id: string;
    template_id?: string;
    href: string;
    title: string;
  }) {
    setBusy(true);
    setError(null);
    try {
      if (rec.template_id) {
        const tpl = templateFor(rec.template_id);
        if (tpl) {
          const created = await createWorkflowApi({
            name: tpl.name,
            description: tpl.description,
            trigger_type: tpl.trigger_type,
            definition: definitionFromTemplate(tpl),
            created_in: "templates",
          });
          router.push(`/app/workflows/${created.workflow.id}`);
          return;
        }
      }
      router.push(rec.href);
    } catch (err) {
      setError(errMessage(err, "Could not create from recommendation"));
    } finally {
      setBusy(false);
    }
  }

  async function onDismiss(id: string) {
    try {
      await dismissRecommendation(id);
      setData((prev) =>
        prev
          ? {
              ...prev,
              recommendations: prev.recommendations.filter((r) => r.id !== id),
            }
          : prev,
      );
    } catch (err) {
      setError(errMessage(err, "Could not dismiss recommendation"));
    }
  }

  const stats = data?.stats;

  return (
    <AutomationShell>
      <div className="space-y-6 p-5">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <section className="grid gap-4 lg:grid-cols-3">
          <div className="rounded-[12px] border border-line bg-white p-4 lg:col-span-1">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-text">
                What do you want to automate?
              </h2>
              <span className="inline-flex items-center gap-1 rounded-full bg-orange-soft px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-orange">
                <Sparkles className="h-3 w-3" />
                AI
              </span>
            </div>
            <textarea
              ref={promptRef}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              rows={4}
              placeholder="When an event happens, do an action"
              className="w-full resize-none rounded-[8px] border border-line px-3 py-2 text-sm outline-none focus:border-primary"
            />
            <p className="mt-2 text-xs text-text-soft">
              Tip: use When [this happens], then [do this].
            </p>
            <div className="mt-3">
              <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-text-soft">
                Prompts for you based on your portal activity
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(data?.ai_prompts || []).map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setPrompt(p.label)}
                    className="rounded-full border border-line bg-bg-muted px-2.5 py-1 text-left text-[11px] text-text hover:border-primary/40"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>
            <button
              type="button"
              disabled={busy || !prompt.trim()}
              onClick={() => void onCreateAutomation()}
              className="mt-4 inline-flex h-9 w-full items-center justify-center gap-2 rounded-full bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              {busy && phase === "analyzing"
                ? "Analyzing…"
                : busy && phase === "building"
                  ? "Building…"
                  : busy
                    ? "Working…"
                    : "Create automation"}
            </button>
          </div>

          <div className="rounded-[12px] border border-line bg-white p-4">
            <h2 className="mb-3 text-sm font-semibold">Automation issues to review</h2>
            <p className="text-[11px] uppercase tracking-wide text-text-soft">Total</p>
            <Link
              href="/app/automation/health"
              className="mt-1 block text-3xl font-semibold text-text hover:text-info"
            >
              {stats?.issues_total ?? 0}
            </Link>
            <p className="mt-2 text-xs text-text-muted">
              Workflows with errors in the last 7 days.
            </p>
          </div>

          <div className="rounded-[12px] border border-line bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Pick up where you left off</h2>
              <Link href="/app/workflows" className="text-xs font-medium text-info">
                View all
              </Link>
            </div>
            <ul className="space-y-2">
              {(data?.recent_workflows || []).slice(0, 4).map((w) => (
                <li key={w.id}>
                  <Link
                    href={`/app/workflows/${w.id}`}
                    className="flex items-center justify-between gap-2 rounded-[8px] border border-line px-3 py-2 hover:bg-bg-muted"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-text">{w.name}</p>
                      <p className="text-[11px] text-text-soft">{w.trigger_type}</p>
                    </div>
                    <StatusPill tone={w.status === "active" ? "success" : "muted"}>
                      {w.status === "active" ? "On" : "Off"}
                    </StatusPill>
                  </Link>
                </li>
              ))}
              {!data?.recent_workflows?.length ? (
                <li className="py-6 text-center text-sm text-text-soft">
                  No workflows yet — create one with AI or from a template.
                </li>
              ) : null}
            </ul>
          </div>
        </section>

        <section>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold">Discover more automations</h2>
            <Link
              href="/app/automation/templates"
              className="text-xs font-medium text-info"
            >
              View all templates
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {(data?.recommendations || []).map((rec) => (
              <article
                key={rec.id}
                className="relative rounded-[12px] border border-line bg-white p-4"
              >
                <button
                  type="button"
                  aria-label="Dismiss"
                  onClick={() => void onDismiss(rec.id)}
                  className="absolute right-2 top-2 rounded-[6px] p-1 text-text-soft hover:bg-bg-muted hover:text-text"
                >
                  <X className="h-4 w-4" />
                </button>
                <h3 className="pr-6 text-sm font-semibold text-text">{rec.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-text-muted">
                  {rec.description}
                </p>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onTryRecommendation(rec)}
                  className="mt-3 inline-flex h-8 items-center rounded-full border border-line px-3 text-xs font-semibold text-text hover:bg-bg-muted disabled:opacity-50"
                >
                  {rec.cta.includes("Try") ? "Try this automation" : rec.cta}
                </button>
              </article>
            ))}
            {!data?.recommendations?.length ? (
              <p className="col-span-full rounded-[12px] border border-dashed border-line px-4 py-8 text-center text-sm text-text-soft">
                No recommendations right now — browse the template library.
              </p>
            ) : null}
          </div>
        </section>

        <section>
          <h2 className="mb-3 text-sm font-semibold">Monitor automations</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-[12px] border border-line bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold">Automations by object</h3>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {(data?.sources || []).map((s) => (
                  <Link
                    key={s.id}
                    href={s.href}
                    className="rounded-[8px] border border-line px-3 py-2 hover:bg-bg-muted"
                  >
                    <p className="text-[11px] text-text-soft">{s.label}</p>
                    <p className="text-xl font-semibold text-text">{s.count}</p>
                  </Link>
                ))}
              </div>
            </div>
            <div className="rounded-[12px] border border-line bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold">Workflow enrollments</h3>
              <MiniBars
                items={(data?.enrollments_by_month || []).map((m) => ({
                  label: m.month,
                  count: m.count,
                }))}
                emptyLabel="No enrollments yet"
              />
            </div>
            <div className="rounded-[12px] border border-line bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold">Most used workflow actions</h3>
              <MiniBars
                items={(data?.action_usage || []).map((a) => ({
                  label: a.type,
                  count: a.count,
                }))}
                emptyLabel="No actions in workflows yet"
              />
            </div>
            <div className="rounded-[12px] border border-line bg-white p-4">
              <h3 className="mb-3 text-sm font-semibold">Discover apps to automate</h3>
              <ul className="space-y-2">
                {(data?.apps || []).map((app) => (
                  <li key={app.id}>
                    <Link
                      href={app.href}
                      className="block rounded-[8px] border border-line px-3 py-2 hover:bg-bg-muted"
                    >
                      <p className="text-sm font-medium text-text">{app.name}</p>
                      <p className="text-xs text-text-muted">{app.description}</p>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      </div>

      {mounted && assistantOpen
        ? createPortal(
            <div className="pointer-events-none fixed inset-0 z-[100]">
              <div
                role="dialog"
                aria-label="Automation assistant"
                className="pointer-events-auto absolute top-3 bottom-3 left-3 flex w-[min(420px,calc(100vw-1.5rem))] flex-col overflow-hidden rounded-[16px] border border-line bg-white shadow-[0_12px_40px_rgba(0,0,0,0.28)] md:left-[268px]"
              >
                <div className="flex items-center justify-between border-b border-line px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-orange" />
                    <p className="text-sm font-semibold">Automation assistant</p>
                  </div>
                  <div className="flex items-center gap-2">
                    {phase === "proposal" ? (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void onApproveAndBuild()}
                        className="inline-flex h-8 items-center rounded-[6px] bg-primary px-3 text-xs font-bold text-white disabled:opacity-50"
                      >
                        Approve and build
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={resetAssistant}
                      className="rounded-[6px] p-1 text-text-soft hover:bg-bg-muted"
                      aria-label="Close assistant"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="flex-1 space-y-4 overflow-y-auto p-4">
                  {sessionPrompt ? (
                    <div className="ml-6 rounded-[12px] bg-bg-muted px-3 py-2.5 text-sm text-text">
                      {sessionPrompt}
                    </div>
                  ) : null}

                  {phase === "analyzing" || phase === "building" ? (
                    <div className="flex items-center gap-2 text-sm text-text-muted">
                      <Sparkles className="h-4 w-4 animate-pulse text-orange" />
                      <span>
                        {phase === "building"
                          ? "Building your draft…"
                          : "Analyzing your portal…"}
                      </span>
                    </div>
                  ) : null}

                  {analysisText &&
                  phase !== "analyzing" &&
                  phase !== "building" ? (
                    <p className="text-sm leading-relaxed text-text">
                      {analysisText}
                    </p>
                  ) : null}

                  {phase === "clarify" && clarify ? (
                    <div className="rounded-[12px] border border-line bg-white p-3 shadow-sm">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-text-soft">
                          {clarify.progress.current} / {clarify.progress.total}
                        </p>
                        <button
                          type="button"
                          onClick={() => void onSkipClarify()}
                          disabled={busy}
                          className="rounded-[6px] px-2 py-1 text-xs font-medium text-text-muted hover:bg-bg-muted"
                        >
                          Skip
                        </button>
                      </div>
                      <p className="text-sm font-medium text-text">
                        {clarify.question.prompt}
                      </p>
                      <ul className="mt-3 space-y-2">
                        {clarify.question.options.map((opt, idx) => (
                          <li key={opt.id}>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setSelectedOption(opt.id);
                                const next: ClarifyAnswer[] = [
                                  ...answers,
                                  {
                                    question_id: clarify.question.id,
                                    option_id: opt.id,
                                    free_text: freeText.trim() || null,
                                  },
                                ];
                                setAnswers(next);
                                void runGenerate({
                                  nextPrompt: sessionPrompt,
                                  nextAnswers: next,
                                  refine: refineText,
                                });
                              }}
                              className="flex w-full items-start gap-2 rounded-[8px] border border-line px-3 py-2 text-left text-sm hover:bg-bg-muted"
                            >
                              <span className="font-medium text-text-soft">
                                {idx + 1}.
                              </span>
                              {opt.label}
                            </button>
                          </li>
                        ))}
                      </ul>
                      <div className="mt-3 flex items-center gap-2 rounded-[999px] border border-line bg-bg-muted/60 px-3 py-1.5">
                        <Paperclip className="h-3.5 w-3.5 shrink-0 text-text-soft" />
                        <input
                          value={freeText}
                          onChange={(e) => setFreeText(e.target.value)}
                          placeholder={
                            clarify.question.free_text_placeholder ||
                            "Something else"
                          }
                          className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-text-soft"
                          onKeyDown={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              void onSubmitClarify();
                            }
                          }}
                        />
                        <button
                          type="button"
                          onClick={() => void onSubmitClarify()}
                          disabled={busy || (!selectedOption && !freeText.trim())}
                          className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-orange text-white disabled:opacity-40"
                          aria-label="Submit answer"
                        >
                          <Send className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {phase === "proposal" && proposal ? (
                    <div className="space-y-3">
                      <ol className="space-y-3 text-sm text-text">
                        {proposal.steps.map((step, i) => (
                          <li key={`${step.title}-${i}`} className="flex gap-2">
                            <span className="font-semibold text-text-soft">
                              {i + 1}.
                            </span>
                            <div>
                              <p className="font-medium">{step.title}</p>
                              {step.detail ? (
                                <p className="text-xs text-text-muted">
                                  {step.detail}
                                </p>
                              ) : null}
                            </div>
                          </li>
                        ))}
                      </ol>
                      {proposal.notes.length ? (
                        <p className="text-xs text-text-muted">
                          {proposal.notes.join(" ")}
                        </p>
                      ) : null}
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void onApproveAndBuild()}
                          className="inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
                        >
                          Approve and build
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => composerRef.current?.focus()}
                          className="inline-flex h-9 items-center rounded-[6px] border border-line bg-white px-4 text-sm font-semibold text-text"
                        >
                          Refine
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {phase === "ready" && draft ? (
                    <div className="space-y-3">
                      <p className="text-sm leading-relaxed text-text">
                        I&apos;ve created{" "}
                        <Link
                          href={draft.href}
                          className="font-semibold text-info underline-offset-2 hover:underline"
                        >
                          {draft.name}
                        </Link>{" "}
                        as a draft.
                      </p>
                      <p className="text-xs text-text-muted">
                        Publishing will make it live and run actions on real data.
                      </p>
                      {publishAsked && !publishDone ? (
                        <div className="rounded-[12px] border border-line p-3">
                          <p className="text-sm font-medium text-text">
                            Would you like to publish this workflow now?
                          </p>
                          <ul className="mt-2 space-y-2">
                            <li>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void onPublishChoice(true)}
                                className="flex w-full rounded-[8px] border border-line px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              >
                                1. Yes, publish it
                              </button>
                            </li>
                            <li>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void onPublishChoice(false)}
                                className="flex w-full rounded-[8px] border border-line px-3 py-2 text-left text-sm hover:bg-bg-muted"
                              >
                                2. Not yet
                              </button>
                            </li>
                          </ul>
                        </div>
                      ) : null}
                      {publishDone ? (
                        <p className="text-sm text-text">
                          Published. You can open{" "}
                          <Link
                            href={draft.href}
                            className="font-semibold text-info hover:underline"
                          >
                            {draft.name}
                          </Link>{" "}
                          on the canvas.
                        </p>
                      ) : null}
                    </div>
                  ) : null}
                </div>

                <div className="border-t border-line p-3">
                  <div className="flex items-center gap-2 rounded-[999px] border border-line bg-bg-muted/50 px-3 py-1.5">
                    <Paperclip className="h-3.5 w-3.5 shrink-0 text-text-soft" />
                    <input
                      ref={composerRef}
                      value={composer}
                      onChange={(e) => setComposer(e.target.value)}
                      placeholder="Ask assistant or refine…"
                      className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-text-soft"
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          void onRefineSubmit();
                        }
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => void onRefineSubmit()}
                      disabled={busy || !composer.trim() || phase === "ready"}
                      className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-primary text-white disabled:opacity-40"
                      aria-label="Send refine"
                    >
                      <Send className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>,
            document.body,
          )
        : null}
    </AutomationShell>
  );
}

export default function AutomationOverviewPage() {
  return (
    <Suspense fallback={<div className="p-5 text-sm text-text-muted">Loading…</div>}>
      <AutomationOverviewInner />
    </Suspense>
  );
}
