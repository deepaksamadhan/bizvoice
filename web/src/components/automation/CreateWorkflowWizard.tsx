"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/Dialog";
import {
  buildDefaultGraph,
  definitionFromGraph,
} from "@/components/workflows/flowModel";
import { ApiError } from "@/lib/api/client";
import { createWorkflow } from "@/lib/api/workflows";

export type EnrollmentStyle = "manual" | "schedule" | "criteria";

export type ObjectType =
  | "contact"
  | "company"
  | "deal"
  | "ticket"
  | "task"
  | "lead";

const ENROLLMENT_OPTIONS: {
  id: EnrollmentStyle;
  title: string;
  blurb: string;
}[] = [
  {
    id: "manual",
    title: "Manual enrollment",
    blurb: "Enroll records yourself whenever you want this workflow to run.",
  },
  {
    id: "schedule",
    title: "Based on a schedule",
    blurb: "Run on a set frequency. Starts as manual until you add schedule criteria.",
  },
  {
    id: "criteria",
    title: "When a record meets filter criteria",
    blurb: "Enroll automatically when a CRM event happens for the selected object.",
  },
];

const OBJECT_OPTIONS: { id: ObjectType; label: string }[] = [
  { id: "contact", label: "Contact" },
  { id: "company", label: "Company" },
  { id: "deal", label: "Deal" },
  { id: "ticket", label: "Ticket" },
  { id: "task", label: "Task" },
  { id: "lead", label: "Lead" },
];

const DEFAULT_EVENT: Record<ObjectType, string> = {
  contact: "contact.created",
  company: "company.created",
  deal: "deal.created",
  ticket: "ticket.created",
  task: "task.created",
  lead: "lead.created",
};

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

type Props = {
  open: boolean;
  onClose: () => void;
  /** Preselect enrollment when opened from deep-links */
  initialEnrollment?: EnrollmentStyle;
  initialObject?: ObjectType;
};

export function CreateWorkflowWizard({
  open,
  onClose,
  initialEnrollment = "criteria",
  initialObject = "contact",
}: Props) {
  const router = useRouter();
  const [step, setStep] = useState<1 | 2>(1);
  const [enrollment, setEnrollment] =
    useState<EnrollmentStyle>(initialEnrollment);
  const [objectType, setObjectType] = useState<ObjectType>(initialObject);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const triggerType = useMemo(() => {
    if (enrollment === "manual" || enrollment === "schedule") return "manual";
    return DEFAULT_EVENT[objectType];
  }, [enrollment, objectType]);

  async function onCreate() {
    setBusy(true);
    setError(null);
    try {
      const name =
        enrollment === "manual"
          ? `Manual ${OBJECT_OPTIONS.find((o) => o.id === objectType)?.label ?? "record"} workflow`
          : enrollment === "schedule"
            ? `Scheduled ${OBJECT_OPTIONS.find((o) => o.id === objectType)?.label ?? "record"} workflow`
            : `${OBJECT_OPTIONS.find((o) => o.id === objectType)?.label ?? "Record"} event workflow`;
      const g = buildDefaultGraph(triggerType, [], { configured: true });
      const definition = definitionFromGraph(triggerType, g.nodes, g.edges);
      const created = await createWorkflow({
        name,
        description: `Created from scratch · ${enrollment} · ${objectType}`,
        trigger_type: triggerType,
        definition,
        created_in: "workflows",
      });
      onClose();
      router.push(`/app/workflows/${created.workflow.id}`);
    } catch (err) {
      setError(errMessage(err, "Could not create workflow"));
      setBusy(false);
    }
  }

  function handleOpenChange(next: boolean) {
    if (!next) {
      onClose();
      setStep(1);
      setError(null);
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Create workflow</DialogTitle>
          <DialogDescription>
            {step === 1
              ? "Choose how records should enroll in this workflow."
              : "Choose which CRM object this workflow applies to."}
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="px-5 py-4">
          {error ? (
            <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
              {error}
            </p>
          ) : null}

          {step === 1 ? (
            <ul className="space-y-2">
              {ENROLLMENT_OPTIONS.map((opt) => (
                <li key={opt.id}>
                  <button
                    type="button"
                    onClick={() => setEnrollment(opt.id)}
                    className={`flex w-full flex-col gap-0.5 rounded-[10px] border px-4 py-3 text-left transition ${
                      enrollment === opt.id
                        ? "border-primary bg-bg-muted"
                        : "border-line hover:bg-bg-muted"
                    }`}
                  >
                    <span className="text-sm font-semibold text-text">
                      {opt.title}
                    </span>
                    <span className="text-xs text-text-muted">{opt.blurb}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {OBJECT_OPTIONS.map((opt) => (
                <li key={opt.id}>
                  <button
                    type="button"
                    onClick={() => setObjectType(opt.id)}
                    className={`flex h-16 w-full items-center justify-center rounded-[10px] border text-sm font-semibold transition ${
                      objectType === opt.id
                        ? "border-primary bg-bg-muted text-text"
                        : "border-line text-text-muted hover:bg-bg-muted hover:text-text"
                    }`}
                  >
                    {opt.label}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </DialogBody>
        <DialogFooter className="flex items-center justify-end gap-2">
          {step === 2 ? (
            <button
              type="button"
              onClick={() => setStep(1)}
              className="inline-flex h-9 items-center rounded-full border border-line px-4 text-sm font-medium"
            >
              Back
            </button>
          ) : (
            <button
              type="button"
              onClick={() => handleOpenChange(false)}
              className="inline-flex h-9 items-center rounded-full border border-line px-4 text-sm font-medium"
            >
              Cancel
            </button>
          )}
          {step === 1 ? (
            <button
              type="button"
              onClick={() => setStep(2)}
              className="inline-flex h-9 items-center rounded-full bg-primary px-4 text-sm font-bold text-white"
            >
              Next
            </button>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => void onCreate()}
              className="inline-flex h-9 items-center rounded-full bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
            >
              {busy ? "Creating…" : "Create workflow"}
            </button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
