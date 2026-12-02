"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, Sparkles } from "lucide-react";
import { CreateWorkflowWizard } from "@/components/automation/CreateWorkflowWizard";
import { HubShell } from "@/components/hub/HubShell";

export const AUTOMATION_TABS = [
  { href: "/app/automation", label: "Overview", exact: true },
  { href: "/app/workflows", label: "Workflows" },
  { href: "/app/automation/analyze", label: "Analyze" },
  { href: "/app/automation/health", label: "Health" },
];

type Props = {
  children: ReactNode;
  subtitle?: string;
  extraActions?: ReactNode;
};

export function AutomationCreateMenu() {
  const [open, setOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <>
      <div className="relative" ref={rootRef}>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex h-9 items-center gap-1.5 rounded-full bg-primary px-4 text-sm font-bold text-white hover:bg-primary-hover"
          aria-expanded={open}
          aria-haspopup="menu"
        >
          Create workflow
          <ChevronDown className="h-4 w-4 opacity-90" />
        </button>
        {open ? (
          <div
            role="menu"
            className="absolute right-0 z-40 mt-2 w-[260px] overflow-hidden rounded-[10px] border border-line bg-white shadow-[0_12px_40px_rgba(15,23,42,0.12)]"
          >
            <button
              type="button"
              role="menuitem"
              className="flex w-full items-start gap-2 px-4 py-3 text-left hover:bg-bg-muted"
              onClick={() => {
                setOpen(false);
                setWizardOpen(true);
              }}
            >
              <span className="text-sm font-semibold text-text">From scratch</span>
            </button>
            <Link
              href="/app/automation/templates"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="block px-4 py-3 text-sm font-semibold text-text hover:bg-bg-muted"
            >
              From template
            </Link>
            <Link
              href="/app/automation?focus=ai"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2 px-4 py-3 text-sm font-semibold text-text hover:bg-bg-muted"
            >
              <Sparkles className="h-4 w-4 text-orange" />
              With AI
            </Link>
          </div>
        ) : null}
      </div>
      <CreateWorkflowWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
      />
    </>
  );
}

export function AutomationShell({ children, subtitle, extraActions }: Props) {
  return (
    <HubShell
      title="Automation"
      subtitle={
        subtitle ??
        "Create automations with AI, discover recommendations, and monitor workflows."
      }
      tabs={AUTOMATION_TABS}
      actions={
        <>
          <Link
            href="/app/automation/health"
            className="inline-flex h-9 items-center rounded-full border border-line bg-white px-3.5 text-sm font-medium text-text hover:bg-bg-muted"
          >
            Review automation issues
          </Link>
          {extraActions}
          <AutomationCreateMenu />
        </>
      }
    >
      {children}
    </HubShell>
  );
}
