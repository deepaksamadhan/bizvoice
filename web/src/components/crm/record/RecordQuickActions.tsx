"use client";

import {
  CalendarDays,
  CheckSquare,
  Loader2,
  Mail,
  MoreHorizontal,
  Phone,
  StickyNote,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { MenuItem } from "./ActionMenu";

export type QuickActionId = "note" | "email" | "call" | "task" | "meeting";

type Props = {
  onAction: (id: QuickActionId) => void;
  disabled?: Partial<Record<QuickActionId, boolean>>;
  busy?: Partial<Record<QuickActionId, boolean>>;
  more?: MenuItem[];
  /** Restrict which actions appear (lead page omits task/meeting without a contact). */
  only?: QuickActionId[];
};

const ACTIONS: { id: QuickActionId; label: string; icon: ReactNode }[] = [
  { id: "note", label: "Note", icon: <StickyNote className="h-[18px] w-[18px]" /> },
  { id: "email", label: "Email", icon: <Mail className="h-[18px] w-[18px]" /> },
  { id: "call", label: "Call", icon: <Phone className="h-[18px] w-[18px]" /> },
  { id: "task", label: "Task", icon: <CheckSquare className="h-[18px] w-[18px]" /> },
  { id: "meeting", label: "Meeting", icon: <CalendarDays className="h-[18px] w-[18px]" /> },
];

function RoundButton({
  label,
  icon,
  onClick,
  disabled,
}: {
  label: string;
  icon: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="group flex w-12 flex-col items-center gap-1.5 disabled:cursor-not-allowed disabled:opacity-40"
    >
      <span className="flex h-12 w-12 items-center justify-center rounded-full border border-line-strong bg-white text-text transition group-hover:border-primary group-hover:bg-primary-soft group-hover:text-primary">
        {icon}
      </span>
      <span className="text-xs text-text">{label}</span>
    </button>
  );
}

/** Six round HubSpot actions: Note, Email, Call, Task, Meeting, More. */
export function RecordQuickActions({ onAction, disabled, busy, more, only }: Props) {
  const [moreOpen, setMoreOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!moreOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setMoreOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [moreOpen]);

  const actions = only ? ACTIONS.filter((a) => only.includes(a.id)) : ACTIONS;

  return (
    <div className="flex items-start justify-between gap-1">
      {actions.map((a) => (
        <RoundButton
          key={a.id}
          label={a.label}
          icon={busy?.[a.id] ? <Loader2 className="h-[18px] w-[18px] animate-spin" /> : a.icon}
          onClick={() => onAction(a.id)}
          disabled={disabled?.[a.id] || busy?.[a.id]}
        />
      ))}
      {more?.length ? (
        <div ref={ref} className="relative">
          <RoundButton
            label="More"
            icon={<MoreHorizontal className="h-[18px] w-[18px]" />}
            onClick={() => setMoreOpen((v) => !v)}
          />
          {moreOpen ? (
            <div className="absolute top-full right-0 z-40 mt-1 min-w-[170px] overflow-hidden rounded-[6px] border border-line bg-white py-1 shadow-[var(--shadow)]">
              {more.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  disabled={item.disabled}
                  onClick={() => {
                    setMoreOpen(false);
                    item.onSelect();
                  }}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-text hover:bg-bg-muted disabled:opacity-40"
                >
                  {item.icon}
                  {item.label}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
