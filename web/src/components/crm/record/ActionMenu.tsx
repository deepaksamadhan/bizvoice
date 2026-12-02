"use client";

import { ChevronDown, MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

export type MenuItem = {
  id: string;
  label: string;
  icon?: ReactNode;
  onSelect: () => void;
  danger?: boolean;
  disabled?: boolean;
};

type Props = {
  items: MenuItem[];
  /** "actions" renders a teal `Actions ▾` link; "dots" renders a `…` icon. */
  trigger?: "actions" | "dots";
  label?: string;
  align?: "left" | "right";
};

/** HubSpot-style dropdown used for record, card and row actions. */
export function ActionMenu({
  items,
  trigger = "actions",
  label = "Actions",
  align = "right",
}: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative inline-flex">
      {trigger === "actions" ? (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex items-center gap-1 rounded-[6px] px-1.5 py-1 text-sm text-primary hover:bg-primary-soft"
          aria-haspopup="menu"
          aria-expanded={open}
        >
          {label}
          <ChevronDown className="h-3.5 w-3.5" />
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-full text-text-muted hover:bg-bg-muted hover:text-text"
          aria-label={label}
          aria-haspopup="menu"
          aria-expanded={open}
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
      )}
      {open ? (
        <div
          role="menu"
          className={`absolute top-full z-40 mt-1 min-w-[180px] overflow-hidden rounded-[6px] border border-line bg-white py-1 shadow-[var(--shadow)] ${
            align === "right" ? "right-0" : "left-0"
          }`}
        >
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              role="menuitem"
              disabled={item.disabled}
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
              className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition hover:bg-bg-muted disabled:opacity-40 ${
                item.danger ? "text-alert" : "text-text"
              }`}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
