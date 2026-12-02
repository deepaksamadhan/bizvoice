"use client";

import Link from "next/link";
import { Check, ChevronLeft, Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { initials } from "@/lib/crm/format";
import { ActionMenu, type MenuItem } from "./ActionMenu";

type Props = {
  backHref: string;
  backLabel: string;
  title: string;
  subtitle?: string | null;
  email?: string | null;
  avatarText?: string;
  statusLabel?: string | null;
  menu?: MenuItem[];
  /** Quick action row rendered under the identity block. */
  children?: ReactNode;
};

/** HubSpot record header: back link, Actions menu, avatar, teal name, email copy. */
export function RecordHeaderCard({
  backHref,
  backLabel,
  title,
  subtitle,
  email,
  avatarText,
  statusLabel,
  menu,
  children,
}: Props) {
  const [copied, setCopied] = useState(false);

  async function copyEmail() {
    if (!email) return;
    try {
      await navigator.clipboard.writeText(email);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <section className="card p-4">
      <div className="flex items-center justify-between gap-2">
        <Link
          href={backHref}
          className="inline-flex items-center gap-0.5 text-sm text-primary hover:underline"
        >
          <ChevronLeft className="h-4 w-4" />
          {backLabel}
        </Link>
        {menu?.length ? <ActionMenu items={menu} /> : null}
      </div>

      <div className="mt-4 flex items-start gap-3">
        <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-[#7FDED2] text-lg text-[#00494B]">
          {avatarText ?? initials(title)}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="flex items-center gap-1.5 text-[26px] leading-tight font-normal text-primary">
            <span className="truncate">{title}</span>
            <ExternalLink className="h-4 w-4 shrink-0 text-primary/70" />
          </h1>
          {subtitle ? (
            <p className="mt-0.5 truncate text-sm text-text">{subtitle}</p>
          ) : null}
          {email ? (
            <div className="mt-0.5 flex min-w-0 items-center gap-1 text-sm text-text-muted">
              <span className="truncate">{email}</span>
              <button
                type="button"
                onClick={() => void copyEmail()}
                className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full hover:bg-bg-muted"
                aria-label="Copy email"
              >
                {copied ? (
                  <Check className="h-3.5 w-3.5 text-green" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
          ) : null}
          {statusLabel ? (
            <span className="mt-2 inline-flex rounded-[6px] bg-orange-soft px-2 py-0.5 text-xs capitalize text-orange">
              {statusLabel}
            </span>
          ) : null}
        </div>
      </div>

      {children ? <div className="mt-5">{children}</div> : null}
    </section>
  );
}
