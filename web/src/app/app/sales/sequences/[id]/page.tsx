"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ApiError } from "@/lib/api/client";
import {
  getSequence,
  updateSequence,
  type SequenceDetail,
  type SequenceStep,
} from "@/lib/api/salesWorkspace";
import { useAuth } from "@/lib/auth/AuthProvider";

const STEP_TYPES = [
  {
    id: "automated_email",
    label: "Automated email",
    hint: "Automatically send an email for me",
  },
  {
    id: "manual_email",
    label: "Manual email task",
    hint: "Get a task reminder to send an email",
  },
  {
    id: "call",
    label: "Call task",
    hint: "Get a task reminder to make a call",
  },
  {
    id: "general",
    label: "General task",
    hint: "Set a general task reminder",
  },
  {
    id: "linkedin_inmail",
    label: "LinkedIn InMail",
    hint: "Manual reminder (Sales Navigator)",
  },
  {
    id: "linkedin_connection",
    label: "LinkedIn Connection",
    hint: "Manual reminder (Sales Navigator)",
  },
] as const;

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function SequenceEditorPage() {
  const { id } = useParams<{ id: string }>();
  const { ready, tenantId } = useAuth();
  const [tab, setTab] = useState<"steps" | "settings" | "automate">("steps");
  const [seq, setSeq] = useState<SequenceDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const s = await getSequence(id);
      setSeq(s);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Could not load sequence"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId || !id) return;
    void load();
  }, [ready, tenantId, id, load]);

  async function save(patch: Partial<SequenceDetail>) {
    if (!seq) return;
    setSaving(true);
    try {
      const next = await updateSequence(seq.id, {
        name: patch.name ?? seq.name,
        status: patch.status ?? seq.status,
        unenroll_on_reply: patch.unenroll_on_reply ?? seq.unenroll_on_reply,
        unenroll_on_meeting:
          patch.unenroll_on_meeting ?? seq.unenroll_on_meeting,
        steps: patch.steps ?? seq.steps,
        settings_json: patch.settings_json ?? seq.settings_json ?? undefined,
      });
      setSeq(next);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Could not save sequence"));
    } finally {
      setSaving(false);
    }
  }

  function addStep(step_type: string) {
    if (!seq) return;
    const steps: SequenceStep[] = [
      ...seq.steps,
      {
        position: seq.steps.length,
        step_type,
        delay_business_days: seq.steps.length === 0 ? 0 : 1,
        title: STEP_TYPES.find((s) => s.id === step_type)?.label ?? "Step",
        body: null,
        pause_until_complete: step_type !== "automated_email",
      },
    ];
    void save({ steps });
  }

  if (!seq && !error) {
    return <p className="p-5 text-sm text-text-soft">Loading sequence…</p>;
  }

  return (
    <div className="p-5">
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Link
          href="/app/sales/sequences/views/all/list"
          className="text-sm text-info"
        >
          ← Back
        </Link>
        <input
          className="min-w-[200px] flex-1 rounded-[8px] border border-line px-3 py-2 text-sm font-semibold"
          value={seq?.name ?? ""}
          onChange={(e) =>
            setSeq((s) => (s ? { ...s, name: e.target.value } : s))
          }
          onBlur={() => seq && void save({ name: seq.name })}
        />
        <button
          type="button"
          disabled={saving}
          onClick={() => seq && void save({ status: "active" })}
          className="rounded-full bg-primary px-4 py-2 text-sm font-bold text-white"
        >
          Save
        </button>
      </div>

      {error ? (
        <p className="mb-4 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}

      <div className="mb-4 flex gap-2 border-b border-line">
        {(
          [
            ["steps", "Steps"],
            ["settings", "Settings"],
            ["automate", "Automate"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`px-3 py-2 text-sm ${
              tab === id
                ? "border-b-2 border-text font-semibold text-text"
                : "text-text-muted"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "steps" && seq ? (
        <div className="grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
          <div className="space-y-2 rounded-[10px] border border-line bg-white p-3">
            <p className="text-xs font-semibold uppercase text-text-soft">
              Add step
            </p>
            {STEP_TYPES.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => addStep(t.id)}
                className="block w-full rounded-[8px] border border-line px-3 py-2 text-left hover:bg-bg-muted"
              >
                <p className="text-sm font-medium text-text">{t.label}</p>
                <p className="text-[11px] text-text-soft">{t.hint}</p>
              </button>
            ))}
          </div>
          <div className="space-y-3">
            <div className="flex flex-wrap gap-4 text-xs text-text-muted">
              <span>Total steps {seq.steps.length}</span>
              <span>
                Days to complete{" "}
                {1 +
                  seq.steps.reduce(
                    (n, s) => n + (s.delay_business_days || 0),
                    0,
                  )}
              </span>
              <span>
                Unenroll criteria{" "}
                {(seq.unenroll_on_reply ? 1 : 0) +
                  (seq.unenroll_on_meeting ? 1 : 0)}
              </span>
            </div>
            {seq.steps.map((step, i) => (
              <div
                key={`${step.position}-${i}`}
                className="rounded-[10px] border border-line bg-white p-4"
              >
                <p className="text-xs font-semibold uppercase text-text-soft">
                  Step {i + 1}
                  {i > 0
                    ? ` · Delay ${step.delay_business_days} business day(s)`
                    : ""}
                </p>
                <p className="mt-1 text-sm font-medium text-text">
                  {STEP_TYPES.find((t) => t.id === step.step_type)?.label ||
                    step.step_type}
                </p>
                <p className="text-xs text-text-soft">{step.title}</p>
                {step.body ? (
                  <p className="mt-2 whitespace-pre-wrap text-sm text-text-muted">
                    {step.body}
                  </p>
                ) : null}
              </div>
            ))}
            {!seq.steps.length ? (
              <p className="text-sm text-text-soft">
                Choose an action for Step 1.
              </p>
            ) : null}
          </div>
        </div>
      ) : null}

      {tab === "settings" && seq ? (
        <div className="max-w-xl space-y-4 rounded-[10px] border border-line bg-white p-4">
          <h3 className="text-sm font-semibold text-text">Follow-up emails</h3>
          <p className="text-xs text-text-soft">
            Execute steps on business days only. Automated email send window
            defaults to 8:00 AM – 6:00 PM (customize later).
          </p>
          <h3 className="text-sm font-semibold text-text">Tasks</h3>
          <p className="text-xs text-text-soft">
            Sequence tasks are assigned to the enrolling user.
          </p>
        </div>
      ) : null}

      {tab === "automate" && seq ? (
        <div className="max-w-xl space-y-4 rounded-[10px] border border-line bg-white p-4">
          <h3 className="text-sm font-semibold text-text">
            Automate your sequence
          </h3>
          <label className="flex items-center justify-between gap-3 text-sm">
            <span>
              When a contact replies to any email → Unenroll from this sequence
            </span>
            <input
              type="checkbox"
              checked={seq.unenroll_on_reply}
              onChange={(e) =>
                void save({ unenroll_on_reply: e.target.checked })
              }
            />
          </label>
          <label className="flex items-center justify-between gap-3 text-sm">
            <span>
              When a contact books a meeting → Unenroll from this sequence
            </span>
            <input
              type="checkbox"
              checked={seq.unenroll_on_meeting}
              onChange={(e) =>
                void save({ unenroll_on_meeting: e.target.checked })
              }
            />
          </label>
          <p className="text-xs text-text-soft">
            Custom automations / workflow enrollment — later.
          </p>
        </div>
      ) : null}
    </div>
  );
}
