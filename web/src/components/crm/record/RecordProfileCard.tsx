"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { StatusPill } from "@/components/StatusPill";

export type RecordProperty = {
  label: string;
  value: ReactNode;
};

export type QuickAction = {
  id: string;
  label: string;
  icon: ReactNode;
  onClick?: () => void;
  href?: string;
  disabled?: boolean;
};

type Props = {
  backHref: string;
  backLabel?: string;
  title: string;
  subtitle?: string | null;
  email?: string | null;
  avatarText?: string;
  statusLabel?: string | null;
  statusTone?: "success" | "info" | "warn" | "violet" | "muted";
  actions?: QuickAction[];
  properties: RecordProperty[];
  footer?: ReactNode;
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).slice(0, 2);
  return parts.map((p) => p[0]?.toUpperCase() ?? "").join("") || "?";
}

export function RecordProfileCard({
  backHref,
  backLabel = "Back",
  title,
  subtitle,
  email,
  avatarText,
  statusLabel,
  statusTone = "info",
  actions = [],
  properties,
  footer,
}: Props) {
  return (
    <div className="card overflow-hidden p-0">
      <div className="border-b border-line px-4 py-3">
        <Link
          href={backHref}
          className="inline-flex items-center gap-1 text-xs font-semibold text-text-muted hover:text-text"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          {backLabel}
        </Link>
      </div>
      <div className="px-4 py-4">
        <div className="flex items-start gap-3">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-bg-sidebar text-sm font-bold text-white">
            {avatarText || initials(title)}
          </span>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-extrabold tracking-tight text-text">
              {title}
            </h1>
            {subtitle ? (
              <p className="mt-0.5 truncate text-sm text-text-muted">{subtitle}</p>
            ) : null}
            {email ? (
              <a
                href={`mailto:${email}`}
                className="mt-1 block truncate text-sm font-semibold text-sky-800 hover:underline"
              >
                {email}
              </a>
            ) : null}
            {statusLabel ? (
              <div className="mt-2">
                <StatusPill tone={statusTone}>{statusLabel}</StatusPill>
              </div>
            ) : null}
          </div>
        </div>

        {actions.length ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {actions.map((a) => {
              const className =
                "inline-flex h-9 min-w-[4.5rem] flex-col items-center justify-center gap-0.5 rounded-xl border border-line bg-white px-2 text-[10px] font-bold text-text-muted transition hover:bg-bg-muted disabled:opacity-40";
              if (a.href) {
                return (
                  <Link key={a.id} href={a.href} className={className}>
                    {a.icon}
                    {a.label}
                  </Link>
                );
              }
              return (
                <button
                  key={a.id}
                  type="button"
                  disabled={a.disabled}
                  onClick={a.onClick}
                  className={className}
                >
                  {a.icon}
                  {a.label}
                </button>
              );
            })}
          </div>
        ) : null}
      </div>

      <div className="border-t border-line px-4 py-3">
        <p className="mb-2 text-[10px] font-bold uppercase tracking-[0.14em] text-text-soft">
          About this record
        </p>
        <dl className="space-y-2.5">
          {properties.map((p) => (
            <div key={p.label} className="grid grid-cols-[110px_1fr] gap-2 text-sm">
              <dt className="text-text-soft">{p.label}</dt>
              <dd className="min-w-0 font-semibold text-text">{p.value || "—"}</dd>
            </div>
          ))}
        </dl>
        {footer ? <div className="mt-3 border-t border-line pt-3">{footer}</div> : null}
      </div>
    </div>
  );
}
