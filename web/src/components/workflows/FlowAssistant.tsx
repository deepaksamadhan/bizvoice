"use client";

import { useState } from "react";
import { Mic, Plus, Send, Sparkles } from "lucide-react";
import { assistWorkflow } from "@/lib/api/workflows";
import { ACTION_CATALOG, TRIGGER_CATALOG } from "./flowModel";

type Msg = { role: "assistant" | "user"; text: string };

type Props = {
  workflowName: string;
  triggerType: string;
  triggerConfigured: boolean;
  actionSummary: string[];
  onAddAction: (type: string) => void;
  onChooseTrigger: () => void;
  /** Optional first assistant message (e.g. after AI generate). */
  seedMessage?: string;
};

const SUGGESTIONS = [
  "Summarize this workflow",
  "Edit this workflow",
  "Add actions to this workflow",
  "What can you help me with?",
];

function localReply(
  prompt: string,
  ctx: {
    workflowName: string;
    triggerType: string;
    triggerConfigured: boolean;
    actionSummary: string[];
  },
): { text: string; actionHint?: string } {
  const q = prompt.toLowerCase();
  if (q.includes("summarize")) {
    if (!ctx.triggerConfigured) {
      return {
        text: `"${ctx.workflowName || "This workflow"}" is still a blank draft. Choose a trigger to start enrollment, then add actions with the + buttons on the canvas.`,
      };
    }
    const steps =
      ctx.actionSummary.length > 0
        ? ctx.actionSummary.map((s, i) => `${i + 1}. ${s}`).join("\n")
        : "No actions yet — only the trigger is set.";
    return {
      text: `Here's the current draft for "${ctx.workflowName}":\n\nTrigger: ${ctx.triggerType}\n\n${steps}`,
    };
  }
  if (q.includes("add action") || q.includes("add actions")) {
    return {
      text: `I can add common CRM actions. Try: "add create task", "add send email", "add delay", or "add if/else".`,
    };
  }
  if (q.includes("help") || q.includes("what can you")) {
    return {
      text: "I can summarize the flow, suggest next actions, add steps (task, email, delay, branch), and explain how enrollment works.",
    };
  }
  for (const a of ACTION_CATALOG) {
    if (q.includes(a.type) || q.includes(a.label.toLowerCase())) {
      return { text: `Adding "${a.label}" to the flow.`, actionHint: a.type };
    }
  }
  for (const t of TRIGGER_CATALOG) {
    if (
      q.includes("trigger") &&
      (q.includes(t.type) || q.includes(t.label.toLowerCase()))
    ) {
      return {
        text: `Open the trigger picker to set "${t.label}".`,
        actionHint: "trigger_picker",
      };
    }
  }
  return {
    text: "I can summarize this workflow, help you pick a trigger, or add actions like Create task, Send email, Delay, and If/else.",
  };
}

export function FlowAssistant({
  workflowName,
  triggerType,
  triggerConfigured,
  actionSummary,
  onAddAction,
  onChooseTrigger,
  seedMessage,
}: Props) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([
    {
      role: "assistant",
      text:
        seedMessage ||
        "Ready when you are. I can help build this automation — start with a trigger or ask me to add actions.",
    },
  ]);

  async function send(prompt: string) {
    const trimmed = prompt.trim();
    if (!trimmed || busy) return;
    setMsgs((m) => [...m, { role: "user", text: trimmed }]);
    setInput("");
    setBusy(true);
    try {
      const res = await assistWorkflow({
        message: trimmed,
        workflow_name: workflowName,
        trigger_type: triggerType,
        trigger_configured: triggerConfigured,
        actions: actionSummary,
      });
      setMsgs((m) => [...m, { role: "assistant", text: res.reply }]);
      const actionSuggestions = (res.suggestions || []).filter(
        (s) => s.type === "action",
      );
      // Only auto-insert when the assistant suggests a single concrete action
      if (actionSuggestions.length === 1) {
        onAddAction(actionSuggestions[0].value);
      }
      if (
        (res.suggestions || []).some(
          (s) => s.type === "open" && s.value === "trigger_picker",
        )
      ) {
        onChooseTrigger();
      }
      const local = localReply(trimmed, {
        workflowName,
        triggerType,
        triggerConfigured,
        actionSummary,
      });
      if (
        local.actionHint &&
        local.actionHint !== "trigger_picker" &&
        actionSuggestions.length === 0
      ) {
        onAddAction(local.actionHint);
      }
      if (local.actionHint === "trigger_picker" && actionSuggestions.length === 0) {
        onChooseTrigger();
      }
    } catch {
      const fallback = localReply(trimmed, {
        workflowName,
        triggerType,
        triggerConfigured,
        actionSummary,
      });
      setMsgs((m) => [...m, { role: "assistant", text: fallback.text }]);
      if (fallback.actionHint === "trigger_picker") onChooseTrigger();
      else if (fallback.actionHint) onAddAction(fallback.actionHint);
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="flex h-full w-[320px] shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-white">
          <Sparkles className="h-3.5 w-3.5" />
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-900">Breeze</p>
          <p className="text-[11px] text-slate-500">Ready when you are</p>
        </div>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto px-3 py-3">
        {msgs.map((m, i) => (
          <div
            key={`${m.role}-${i}`}
            className={`rounded-[10px] px-3 py-2 text-sm leading-relaxed whitespace-pre-wrap ${
              m.role === "user"
                ? "ml-6 bg-slate-900 text-white"
                : "mr-2 bg-slate-50 text-slate-800"
            }`}
          >
            {m.text}
          </div>
        ))}

        <div className="space-y-1.5 pt-1">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              disabled={busy}
              onClick={() => void send(s)}
              className="block w-full rounded-[8px] border border-slate-200 px-3 py-2 text-left text-xs font-medium text-slate-700 hover:border-slate-400 hover:bg-slate-50 disabled:opacity-50"
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="border-t border-slate-100 p-3">
        <div className="mb-2">
          <select
            className="h-8 w-full rounded-[6px] border border-slate-200 bg-white px-2 text-xs text-slate-600"
            defaultValue=""
            aria-label="Choose project"
          >
            <option value="" disabled>
              Choose Project
            </option>
            <option value="bizvoice">BizVoice CRM</option>
            <option value="agent-hub">Agent Hub</option>
          </select>
        </div>
        <div className="flex items-end gap-1.5 rounded-[10px] border border-slate-200 bg-slate-50 p-1.5">
          <button
            type="button"
            className="flex h-8 w-8 items-center justify-center rounded-[6px] text-slate-500 hover:bg-white"
            title="Attach"
          >
            <Plus className="h-4 w-4" />
          </button>
          <textarea
            rows={2}
            value={input}
            disabled={busy}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send(input);
              }
            }}
            placeholder="Ask Breeze Assistant or @ mention"
            className="max-h-24 min-h-[40px] flex-1 resize-none bg-transparent px-1 py-1.5 text-sm outline-none"
          />
          <button
            type="button"
            className="flex h-8 w-8 items-center justify-center rounded-[6px] text-slate-500 hover:bg-white"
            title="Voice"
          >
            <Mic className="h-4 w-4" />
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void send(input)}
            className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
            title="Send"
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </div>
        <p className="mt-1.5 text-[10px] text-slate-400">
          AI-generated content may be inaccurate.
        </p>
      </div>
    </aside>
  );
}
