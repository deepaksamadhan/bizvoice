"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AutomationShell } from "@/components/automation/AutomationShell";
import { ApiError } from "@/lib/api/client";
import {
  WORKFLOW_TEMPLATES,
  definitionFromTemplate,
  type WorkflowTemplate,
} from "@/lib/agent-hub/workflowTemplates";
import { createWorkflow } from "@/lib/api/workflows";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function objectiveOf(t: WorkflowTemplate): string {
  if (t.trigger_type.startsWith("contact")) return "Contacts";
  if (t.trigger_type.startsWith("company")) return "Companies";
  if (t.trigger_type.startsWith("deal")) return "Deals";
  if (t.trigger_type.startsWith("email")) return "Email";
  if (t.trigger_type.startsWith("ticket")) return "Tickets";
  return "General";
}

function TemplatesInner() {
  const router = useRouter();
  const search = useSearchParams();
  const [q, setQ] = useState("");
  const [objective, setObjective] = useState("All");
  const [sort, setSort] = useState("Relevance");
  const [selected, setSelected] = useState<WorkflowTemplate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const all = useMemo(() => Object.values(WORKFLOW_TEMPLATES), []);
  const objectives = useMemo(
    () => ["All", ...Array.from(new Set(all.map(objectiveOf))).sort()],
    [all],
  );

  const filtered = useMemo(() => {
    let rows = all.filter((t) => {
      if (objective !== "All" && objectiveOf(t) !== objective) return false;
      if (!q.trim()) return true;
      const hay = `${t.name} ${t.description}`.toLowerCase();
      return hay.includes(q.trim().toLowerCase());
    });
    if (sort === "Alphabetical") {
      rows = [...rows].sort((a, b) => a.name.localeCompare(b.name));
    } else if (sort === "Newest") {
      rows = [...rows].reverse();
    }
    return rows;
  }, [all, objective, q, sort]);

  async function useTemplate(t: WorkflowTemplate) {
    setBusy(true);
    setError(null);
    try {
      const created = await createWorkflow({
        name: t.name,
        description: t.description,
        trigger_type: t.trigger_type,
        definition: definitionFromTemplate(t),
        created_in: "templates",
      });
      router.push(`/app/workflows/${created.workflow.id}`);
    } catch (err) {
      setError(errMessage(err, "Could not use template"));
      setBusy(false);
    }
  }

  useEffect(() => {
    const useId = search.get("use");
    if (!useId) return;
    const t = WORKFLOW_TEMPLATES[useId];
    if (t) setSelected(t);
  }, [search]);

  return (
    <AutomationShell subtitle="Browse workflow templates and start from a proven pattern.">
      <div className="space-y-4 p-5">
        {error ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search templates"
            className="h-9 flex-1 rounded-[6px] border border-line px-3 text-sm"
          />
          <select
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            className="h-9 rounded-[6px] border border-line px-3 text-sm"
          >
            {objectives.map((o) => (
              <option key={o} value={o}>
                Filters ▾ {o === "All" ? "Objective" : o}
              </option>
            ))}
          </select>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="h-9 rounded-[6px] border border-line px-3 text-sm"
          >
            {["Relevance", "Alphabetical", "Newest", "Most popular"].map((s) => (
              <option key={s} value={s}>
                Sort by ▾ {s}
              </option>
            ))}
          </select>
        </div>

        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <ul className="divide-y divide-line rounded-[12px] border border-line bg-white">
            {filtered.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  onClick={() => setSelected(t)}
                  className={`flex w-full flex-col gap-1 px-4 py-3.5 text-left hover:bg-bg-muted ${
                    selected?.id === t.id ? "bg-bg-muted" : ""
                  }`}
                >
                  <p className="text-sm font-semibold text-text">{t.name}</p>
                  <p className="text-xs text-text-muted">{t.description}</p>
                  <p className="text-[11px] text-text-soft">
                    {objectiveOf(t)} · {t.trigger_type}
                  </p>
                </button>
              </li>
            ))}
            {!filtered.length ? (
              <li className="px-4 py-10 text-center text-sm text-text-soft">
                No templates match your filters.
              </li>
            ) : null}
          </ul>

          <aside className="rounded-[12px] border border-line bg-white p-4">
            {selected ? (
              <>
                <p className="text-[11px] font-medium uppercase tracking-wide text-text-soft">
                  Overview
                </p>
                <h2 className="mt-1 text-base font-semibold">{selected.name}</h2>
                <p className="mt-2 text-sm text-text-muted">{selected.description}</p>
                <div className="mt-4 border-t border-line pt-3">
                  <p className="text-[11px] font-medium uppercase tracking-wide text-text-soft">
                    Details
                  </p>
                  <p className="mt-1 text-xs text-text-muted">
                    Trigger: {selected.trigger_type}
                  </p>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-text">
                    {selected.actions.map((a, i) => (
                      <li key={`${a.type}-${i}`}>{a.type}</li>
                    ))}
                  </ul>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void useTemplate(selected)}
                  className="mt-4 inline-flex h-9 w-full items-center justify-center rounded-full bg-primary text-sm font-bold text-white disabled:opacity-50"
                >
                  Use template
                </button>
              </>
            ) : (
              <p className="py-10 text-center text-sm text-text-soft">
                Select a template to review Overview and Details.
              </p>
            )}
            <Link
              href="/app/workflows?create=blank"
              className="mt-3 block text-center text-xs font-medium text-info"
            >
              Or start from scratch
            </Link>
          </aside>
        </div>
      </div>
    </AutomationShell>
  );
}

export default function AutomationTemplatesPage() {
  return (
    <Suspense fallback={<div className="p-5 text-sm text-text-muted">Loading…</div>}>
      <TemplatesInner />
    </Suspense>
  );
}
