"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, Plus } from "lucide-react";
import { useState } from "react";
import { ActionMenu, type MenuItem } from "./ActionMenu";

export type AssociationRow = {
  id: string;
  title: string;
  subtitle?: string | null;
  href?: string;
  badge?: string | null;
  /** Association label chip (e.g. "Billing contact"). */
  label?: string | null;
  /** Key/value lines under the title (Amount, Close date, Stage…). */
  lines?: { label: string; value: ReactNode }[];
  menu?: MenuItem[];
};

type Props = {
  title: string;
  count?: number;
  items: AssociationRow[];
  emptyLabel: string;
  onAdd?: () => void;
  addLabel?: string;
  defaultOpen?: boolean;
  footer?: ReactNode;
  viewAllHref?: string;
  viewAllLabel?: string;
  /** Rows shown before "View all" collapses the rest. */
  previewLimit?: number;
  children?: ReactNode;
};

/** Collapsible right-sidebar association section (Companies, Deals, Tickets…). */
export function AssociationCard({
  title,
  count,
  items,
  emptyLabel,
  onAdd,
  addLabel = "Add",
  defaultOpen = true,
  footer,
  viewAllHref,
  viewAllLabel,
  previewLimit = 5,
  children,
}: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [showAll, setShowAll] = useState(false);
  const n = count ?? items.length;
  const visible = showAll ? items : items.slice(0, previewLimit);

  return (
    <section className="card p-0">
      <header className="flex items-center gap-2 px-4 py-3">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
        >
          <ChevronDown
            className={`h-4 w-4 shrink-0 text-text transition ${open ? "" : "-rotate-90"}`}
          />
          <span className="truncate text-base text-text">
            {title}
            <span className="ml-1 text-text-muted">({n})</span>
          </span>
        </button>
        {onAdd ? (
          <button
            type="button"
            onClick={onAdd}
            className="inline-flex items-center gap-1 rounded-[6px] px-2 py-1 text-sm text-primary hover:bg-primary-soft"
          >
            <Plus className="h-3.5 w-3.5" />
            {addLabel}
          </button>
        ) : null}
      </header>
      {open ? (
        <div className="border-t border-line px-4 py-3">
          {children}
          {items.length === 0 && !children ? (
            <p className="py-1 text-sm leading-relaxed text-text-muted">{emptyLabel}</p>
          ) : (
            <ul className="space-y-2">
              {visible.map((item) => {
                const titleNode = item.href ? (
                  <Link href={item.href} className="truncate text-sm text-primary hover:underline">
                    {item.title}
                  </Link>
                ) : (
                  <span className="truncate text-sm text-text">{item.title}</span>
                );
                return (
                  <li key={item.id} className="rounded-[6px] border border-line px-3 py-2.5">
                    <div className="flex items-start gap-2">
                      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
                        {titleNode}
                        {item.badge ? (
                          <span className="shrink-0 rounded-[6px] bg-bg-muted px-1.5 py-0.5 text-[11px] text-text-muted">
                            {item.badge}
                          </span>
                        ) : null}
                      </div>
                      {item.menu?.length ? (
                        <ActionMenu trigger="dots" label={`${item.title} actions`} items={item.menu} />
                      ) : null}
                    </div>
                    {item.subtitle ? (
                      <p className="mt-0.5 truncate text-xs text-text-muted">{item.subtitle}</p>
                    ) : null}
                    {item.lines?.length ? (
                      <dl className="mt-1.5 space-y-0.5 text-xs">
                        {item.lines.map((line) => (
                          <div key={line.label} className="flex gap-1">
                            <dt className="text-text-muted">{line.label}:</dt>
                            <dd className="min-w-0 truncate text-text">{line.value}</dd>
                          </div>
                        ))}
                      </dl>
                    ) : null}
                    {item.label ? (
                      <span className="mt-1.5 inline-flex rounded-[6px] bg-cyan-soft px-1.5 py-0.5 text-[11px] text-cyan">
                        {item.label}
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
          {items.length > previewLimit && !showAll ? (
            <button
              type="button"
              onClick={() => setShowAll(true)}
              className="mt-2 text-sm text-primary hover:underline"
            >
              Show {items.length - previewLimit} more
            </button>
          ) : null}
          {viewAllHref && items.length > 0 ? (
            <Link href={viewAllHref} className="mt-2 block text-sm text-primary hover:underline">
              {viewAllLabel ?? `View all associated ${title}`}
            </Link>
          ) : null}
          {footer}
        </div>
      ) : null}
    </section>
  );
}
