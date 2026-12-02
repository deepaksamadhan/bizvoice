"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bot,
  Mic,
  Plus,
  Puzzle,
  Send,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import { ApiError } from "@/lib/api/client";
import { createHubAgent } from "@/lib/api/agentHub";
import {
  STARTING_POINTS,
  startingPointById,
} from "@/lib/agent-hub/startingPoints";
import { useAuth } from "@/lib/auth/AuthProvider";

type Msg = { role: "user" | "assistant" | "status"; text: string };
type Phase = "boot" | "choose" | "building" | "ready";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function CreateHubAgentPage() {
  const router = useRouter();
  const { ready } = useAuth();
  const [phase, setPhase] = useState<Phase>("boot");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([
    { role: "user", text: "Create an agent." },
  ]);

  const selected = useMemo(
    () => (selectedId ? startingPointById(selectedId) : null),
    [selectedId],
  );

  useEffect(() => {
    if (!ready || phase !== "boot") return;
    const t = window.setTimeout(() => {
      setMsgs((m) => [
        ...m,
        {
          role: "assistant",
          text:
            "Here are three starting points:\n\n" +
            STARTING_POINTS.map((s, i) => `${i + 1}. ${s.title}`).join("\n") +
            "\n\nWhich of these would you like to build?",
        },
      ]);
      setPhase("choose");
    }, 600);
    return () => window.clearTimeout(t);
  }, [ready, phase]);

  async function chooseStartingPoint(id: string) {
    const sp = startingPointById(id);
    if (!sp) return;
    setSelectedId(id);
    setPhase("building");
    setMsgs((m) => [
      ...m,
      {
        role: "user",
        text: `Q: Which of these would you like to build?\nA: ${sp.title}`,
      },
      { role: "status", text: "Checking your agent starting point" },
    ]);
    await new Promise((r) => setTimeout(r, 700));
    setMsgs((m) => [
      ...m.filter((x) => x.role !== "status"),
      {
        role: "assistant",
        text: `I'll write instructions for ${sp.name} that ${sp.description.toLowerCase()} Once built, you can test it for free before publishing.`,
      },
    ]);
    setPhase("ready");
  }

  async function continueCreate() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const agent = await createHubAgent({
        name: selected.name,
        description: selected.description,
        objective: selected.objective,
        system_prompt: selected.instructions,
        plan: selected.plan,
        starting_point: selected.id,
        publish: false,
      });
      router.replace(`/app/agent-hub/agents/${agent.id}?mode=edit`);
    } catch (err) {
      setError(errMessage(err, "Could not create agent"));
      setBusy(false);
    }
  }

  function onSend() {
    const text = input.trim();
    if (!text) return;
    setInput("");
    setMsgs((m) => [...m, { role: "user", text }]);
    const lower = text.toLowerCase();
    const match = STARTING_POINTS.find(
      (s) =>
        (lower.includes("enrich") && s.id === "enrich_companies") ||
        (lower.includes("deal") && s.id === "deal_risk") ||
        (lower.includes("research") && s.id === "research_outreach") ||
        lower.includes(s.title.toLowerCase().slice(0, 16)),
    );
    if (match) {
      void chooseStartingPoint(match.id);
      return;
    }
    setMsgs((m) => [
      ...m,
      {
        role: "assistant",
        text: 'Pick one of the three starting points, or say "enrich companies", "deal risk", or "research outreach".',
      },
    ]);
  }

  if (!ready) {
    return <div className="p-6 text-sm text-slate-500">Loading…</div>;
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] overflow-hidden bg-[#f5f8fa]">
      <aside className="flex w-[360px] shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#ff7a59]" />
            <span className="text-sm font-semibold text-slate-900">Breeze</span>
            <span className="h-2 w-2 rounded-full bg-rose-500" />
          </div>
          <button
            type="button"
            onClick={() => router.push("/app/agent-hub/agents")}
            className="rounded p-1 text-slate-500 hover:bg-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto px-3 py-3">
          {msgs.map((m, i) => (
            <div
              key={i}
              className={`rounded-[10px] px-3 py-2 text-sm whitespace-pre-wrap ${
                m.role === "user"
                  ? "ml-4 bg-slate-100 text-slate-800"
                  : m.role === "status"
                    ? "flex items-center gap-2 text-[#ff7a59]"
                    : "mr-2 bg-slate-50 text-slate-800"
              }`}
            >
              {m.role === "status" ? <Sparkles className="h-3.5 w-3.5" /> : null}
              {m.text}
            </div>
          ))}

          {phase === "choose" || phase === "boot" ? (
            <div className="space-y-2 pt-2">
              {STARTING_POINTS.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => void chooseStartingPoint(s.id)}
                  className="block w-full rounded-[8px] border border-slate-200 px-3 py-2.5 text-left hover:border-slate-400 hover:bg-slate-50"
                >
                  <p className="text-sm font-semibold text-slate-900">{s.title}</p>
                  <p className="mt-0.5 text-xs text-slate-500">{s.blurb}</p>
                </button>
              ))}
            </div>
          ) : null}

          {phase === "ready" && selected ? (
            <div className="rounded-[10px] border border-slate-200 bg-white p-3 shadow-sm">
              <p className="text-sm font-semibold text-slate-900">{selected.name}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                {selected.description} Test free before publishing.
              </p>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void continueCreate()}
                  className="h-9 rounded-[6px] bg-[#2e475d] px-3 text-sm font-bold text-white disabled:opacity-50"
                >
                  Continue
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPhase("choose");
                    setSelectedId(null);
                  }}
                  className="h-9 rounded-[6px] border border-slate-200 px-3 text-sm font-medium"
                >
                  Refine
                </button>
              </div>
            </div>
          ) : null}
        </div>

        <div className="border-t border-slate-100 p-3">
          {error ? <p className="mb-2 text-xs text-orange-600">{error}</p> : null}
          <div className="flex items-end gap-1.5 rounded-[10px] border border-slate-200 bg-slate-50 p-1.5">
            <button
              type="button"
              className="flex h-8 w-8 items-center justify-center text-slate-500"
            >
              <Plus className="h-4 w-4" />
            </button>
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  onSend();
                }
              }}
              placeholder="Ask Breeze Assistant or @ mention"
              className="min-h-[40px] flex-1 resize-none bg-transparent px-1 py-1.5 text-sm outline-none"
            />
            <button
              type="button"
              className="flex h-8 w-8 items-center justify-center text-slate-500"
            >
              <Mic className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onSend}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-white"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      <main className="relative flex min-w-0 flex-1 flex-col">
        <div className="flex items-center justify-end gap-4 px-6 py-4 text-sm">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (selected) void continueCreate();
            }}
            className="font-medium text-slate-600 hover:text-slate-900 disabled:opacity-40"
          >
            Skip to agent editor
          </button>
          <button
            type="button"
            onClick={() => router.push("/app/agent-hub/agents")}
            className="font-medium text-slate-600 hover:text-slate-900"
          >
            Cancel
          </button>
        </div>

        <div className="flex flex-1 items-center justify-center px-8 pb-16">
          <div className="max-w-xl text-center">
            <h1 className="font-serif text-3xl font-semibold tracking-tight text-slate-900 md:text-4xl">
              {selected
                ? `Powering up ${selected.name}`
                : "Powering up your agent."}
            </h1>
            <p className="mt-3 text-sm text-slate-500">
              {selected
                ? `Follow detailed instructions to ${selected.title.toLowerCase()}.`
                : "Tell Breeze what you want to achieve — then open the editor to refine actions, context, and inputs."}
            </p>

            {selected ? (
              <div className="mt-10 space-y-5 rounded-[12px] border border-slate-200 bg-white p-5 text-left shadow-sm">
                <section>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Start with an input
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(selected.plan.inputs || []).map((i) => (
                      <span
                        key={i.id}
                        className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700"
                      >
                        {i.label}
                      </span>
                    ))}
                  </div>
                </section>
                <section>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Reference your business context
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(selected.plan.context || []).map((i) => (
                      <span
                        key={i.id}
                        className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700"
                      >
                        {i.label}
                      </span>
                    ))}
                  </div>
                </section>
                <section>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Execute actions to get the job done
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(selected.plan.actions || []).map((i) => (
                      <span
                        key={i.id}
                        className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700"
                      >
                        {i.label}
                        {i.approval_required ? (
                          <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                            Approval required
                          </span>
                        ) : null}
                      </span>
                    ))}
                  </div>
                </section>
              </div>
            ) : null}
          </div>

          <div className="pointer-events-none absolute right-16 top-1/2 hidden -translate-y-1/2 flex-col items-center gap-3 lg:flex">
            <div className="flex h-10 w-10 items-center justify-center rounded-[8px] border border-slate-200 bg-white shadow-sm">
              <Puzzle className="h-4 w-4 text-slate-500" />
            </div>
            <div className="h-8 w-px bg-slate-300" />
            <div className="flex h-14 w-14 items-center justify-center rounded-[10px] border-2 border-sky-300 bg-white shadow-md">
              <Bot className="h-6 w-6 text-slate-700" />
            </div>
            <div className="h-8 w-px bg-slate-300" />
            <div className="flex h-10 w-10 items-center justify-center rounded-[8px] border border-slate-200 bg-white shadow-sm">
              <Workflow className="h-4 w-4 text-slate-500" />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
