"use client";

import {
  CalendarDays,
  CheckCircle2,
  Circle,
  Loader2,
  MessageCircleQuestion,
  RefreshCw,
  Send,
  Sparkles,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui";
import type {
  ContactInsightsResponse,
  ContactMeeting,
  CrmTaskItem,
  InsightPoint,
  InsightSource,
} from "@/lib/api/crm";
import { formatWhen, relativeTime } from "@/lib/crm/format";

type Props = {
  data: ContactInsightsResponse | null;
  loading: boolean;
  refreshing: boolean;
  onRefresh: () => void;
  onAsk: (question: string) => Promise<{ answer: string | null; sources: InsightSource[] }>;
  onCreateEmail: (draft: { subject?: string; body?: string }) => void;
  openTasks: CrmTaskItem[];
  meetings: ContactMeeting[];
  onToggleTask: (task: CrmTaskItem) => void;
};

function Card({
  title,
  badge,
  action,
  children,
}: {
  title: string;
  badge?: boolean;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card p-4">
      <header className="mb-3 flex items-center gap-2">
        <h3 className="text-base text-text">{title}</h3>
        {badge ? (
          <span className="inline-flex items-center gap-1 rounded-[6px] bg-violet-soft px-1.5 py-0.5 text-[11px] text-violet">
            <Sparkles className="h-3 w-3" />
            AI
          </span>
        ) : null}
        <span className="flex-1" />
        {action}
      </header>
      {children}
    </section>
  );
}

function Points({ items, empty, limit }: { items: InsightPoint[]; empty: string; limit?: number }) {
  if (!items.length) return <p className="text-sm text-text-muted">{empty}</p>;
  return (
    <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-text marker:text-text-muted">
      {(limit ? items.slice(0, limit) : items).map((p, i) => (
        <li key={i}>
          {p.text}
          {p.sources.length ? (
            <span className="ml-1 text-xs text-text-muted">[{p.sources.join(", ")}]</span>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

const SENTIMENT_TONE: Record<string, string> = {
  positive: "bg-green",
  neutral: "bg-line-strong",
  negative: "bg-alert",
  mixed: "bg-orange",
};

/** Catch-up tab: AI overview, recent interactions, health and upcoming work. */
export function CatchUpPanel({
  data,
  loading,
  refreshing,
  onRefresh,
  onAsk,
  onCreateEmail,
  openTasks,
  meetings,
  onToggleTask,
}: Props) {
  const [expanded, setExpanded] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [answer, setAnswer] = useState<{ text: string; sources: InsightSource[] } | null>(null);
  const [now] = useState(() => Date.now());

  const insights = data?.insights ?? null;
  const upcoming = meetings
    .filter((m) => m.starts_at && new Date(m.starts_at).getTime() >= now)
    .sort((a, b) => (a.starts_at ?? "").localeCompare(b.starts_at ?? ""));

  async function submitQuestion() {
    if (!question.trim()) return;
    setAsking(true);
    try {
      const res = await onAsk(question.trim());
      setAnswer({ text: res.answer ?? "No answer available.", sources: res.sources });
    } catch (err) {
      setAnswer({ text: err instanceof Error ? err.message : "Question failed", sources: [] });
    } finally {
      setAsking(false);
    }
  }

  const disabledNote = data && !data.enabled;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg text-text">Overview</h2>
        {data?.enabled ? (
          <button
            type="button"
            onClick={() => setAskOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-white px-3 py-1.5 text-sm text-text hover:bg-bg-muted"
          >
            <MessageCircleQuestion className="h-4 w-4 text-violet" />
            Ask a question
          </button>
        ) : null}
      </div>

      {askOpen ? (
        <section className="card space-y-2 p-3">
          <div className="flex items-center gap-2">
            <input
              className="h-9 flex-1 rounded-full border border-line-strong px-4 text-sm outline-none focus:border-primary"
              placeholder="e.g. What did they say about pricing?"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void submitQuestion()}
              autoFocus
            />
            <Button disabled={asking || !question.trim()} onClick={() => void submitQuestion()}>
              {asking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              Ask
            </Button>
          </div>
          {answer ? (
            <div className="rounded-[6px] bg-violet-soft/50 px-3 py-2 text-sm leading-relaxed text-text">
              <p className="whitespace-pre-wrap">{answer.text}</p>
              {answer.sources.length ? (
                <p className="mt-1.5 text-xs text-text-muted">
                  Sources: {answer.sources.map((s) => `${s.id} ${s.label}`).join(" · ")}
                </p>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}

      <Card
        title="Contact insights"
        badge
        action={
          data?.enabled ? (
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="inline-flex items-center gap-1 text-sm text-primary hover:underline disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              {insights ? "Regenerate" : "Generate"}
            </button>
          ) : null
        }
      >
        {loading ? (
          <p className="flex items-center gap-2 text-sm text-text-muted">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading insights…
          </p>
        ) : disabledNote ? (
          <p className="text-sm text-text-muted">
            AI insights are off. Add an OpenAI API key to the backend to summarize calls, notes and
            emails here.
          </p>
        ) : !insights ? (
          <div className="space-y-2">
            <p className="text-sm text-text-muted">
              Generate a summary of this contact&apos;s calls, notes, emails and meetings.
            </p>
            <Button onClick={onRefresh} disabled={refreshing}>
              {refreshing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              Generate insights
            </Button>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-text-muted">
              Generated {relativeTime(data?.generated_at)}
              {data?.source_count ? ` · ${data.source_count} sources` : ""}
              {data?.stale ? " · new activity since — regenerate to update" : ""}
            </p>
            <Points
              items={insights.summary_points}
              empty="Nothing to summarize yet."
              limit={expanded ? undefined : 3}
            />
            {expanded && insights.suggested_actions.length ? (
              <div>
                <p className="mb-1 text-sm text-text">Suggested next steps</p>
                <Points items={insights.suggested_actions} empty="" />
              </div>
            ) : null}
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="text-sm text-primary hover:underline"
            >
              {expanded ? "See less" : "See more"}
            </button>
          </div>
        )}
      </Card>

      {insights ? (
        <>
          <Card title="Recent interactions" badge>
            <Points items={insights.recent_interactions} empty="No recent interactions." />
          </Card>

          <h2 className="pt-2 text-lg text-text">Health</h2>
          <div className="grid gap-3 lg:grid-cols-3">
            <Card title="Sentiment" badge>
              <p className="text-sm capitalize text-text">{insights.sentiment.label}</p>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-bg-muted">
                <div
                  className={`h-full rounded-full ${SENTIMENT_TONE[insights.sentiment.label] ?? "bg-line-strong"}`}
                  style={{ width: `${Math.round(insights.sentiment.score * 100)}%` }}
                />
              </div>
              {insights.sentiment.explanation ? (
                <p className="mt-2 text-sm leading-relaxed text-text-muted">
                  {insights.sentiment.explanation}
                </p>
              ) : null}
              <Button
                variant="secondary"
                className="mt-3"
                onClick={() =>
                  onCreateEmail({
                    subject: "Following up",
                    body: insights.suggested_actions[0]?.text ?? "",
                  })
                }
              >
                Create an email
              </Button>
            </Card>
            <Card title="Challenges" badge>
              <Points items={insights.challenges} empty="No challenges mentioned." />
            </Card>
            <Card title="Positive feedback" badge>
              <Points items={insights.positive_feedback} empty="No positive feedback yet." />
            </Card>
          </div>
        </>
      ) : null}

      <h2 className="pt-2 text-lg text-text">Upcoming</h2>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title={`Open tasks (${openTasks.length})`}>
          {openTasks.length === 0 ? (
            <p className="text-sm text-text-muted">No open tasks.</p>
          ) : (
            <ul className="space-y-2">
              {openTasks.slice(0, 5).map((t) => (
                <li key={t.id} className="flex items-start gap-2 text-sm">
                  <button
                    type="button"
                    onClick={() => onToggleTask(t)}
                    className="mt-0.5 text-text-muted hover:text-primary"
                    aria-label="Complete task"
                  >
                    {t.status === "completed" ? (
                      <CheckCircle2 className="h-4 w-4 text-green" />
                    ) : (
                      <Circle className="h-4 w-4" />
                    )}
                  </button>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-text">{t.title}</span>
                    <span className={`text-xs ${t.overdue ? "text-alert" : "text-text-muted"}`}>
                      {t.due_at ? `Due ${formatWhen(t.due_at)}` : "No due date"}
                      {t.overdue ? " · overdue" : ""}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Next meeting">
          {upcoming[0] ? (
            <div className="flex items-start gap-2 text-sm">
              <CalendarDays className="mt-0.5 h-4 w-4 text-text-muted" />
              <div>
                <div className="text-text">{upcoming[0].title}</div>
                <div className="text-xs text-text-muted">{formatWhen(upcoming[0].starts_at)}</div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-text-muted">No upcoming meetings.</p>
          )}
        </Card>
      </div>
    </div>
  );
}
