"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronDown, GitBranch, Sparkles } from "lucide-react";

export function AgentHubCreateMenu() {
  const [open, setOpen] = useState(false);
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
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-9 items-center gap-1.5 rounded-[6px] bg-primary px-3.5 text-sm font-bold text-white hover:bg-primary-hover"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        Create
        <ChevronDown className="h-4 w-4 opacity-90" />
      </button>
      {open ? (
        <div
          role="menu"
          className="absolute right-0 z-30 mt-2 w-[320px] overflow-hidden rounded-[10px] border border-line bg-white shadow-[0_12px_40px_rgba(15,23,42,0.12)]"
        >
          <Link
            href="/app/workflows?create=1"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex gap-3 px-4 py-3.5 hover:bg-bg-muted"
          >
            <GitBranch className="mt-0.5 h-5 w-5 shrink-0 text-text-muted" />
            <span>
              <span className="block text-sm font-semibold text-text">
                Workflow
              </span>
              <span className="mt-0.5 block text-xs leading-snug text-text-muted">
                Runs the steps you define. Predictable and repeatable.
              </span>
            </span>
          </Link>
          <div className="h-px bg-line" />
          <Link
            href="/app/agent-hub/agents/create"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex gap-3 px-4 py-3.5 hover:bg-bg-muted"
          >
            <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-orange" />
            <span>
              <span className="block text-sm font-semibold text-text">
                Agent
              </span>
              <span className="mt-0.5 block text-xs leading-snug text-text-muted">
                Figures out the steps on its own. Adapts as it goes.
              </span>
            </span>
          </Link>
          <div className="border-t border-line px-4 py-2">
            <Link
              href="/app/agent-hub/agents?tab=marketplace"
              onClick={() => setOpen(false)}
              className="text-xs font-medium text-info hover:underline"
            >
              Browse marketplace
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}