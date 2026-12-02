"use client";

import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { Panel } from "@/components/ui";

export type HubTab = {
  href: string;
  label: string;
  exact?: boolean;
  /** Extra path prefixes that should mark this tab active (e.g. Overview + campaigns table). */
  alsoMatch?: string[];
};

type Props = {
  title: string;
  subtitle?: string;
  tabs: HubTab[];
  actions?: ReactNode;
  children: ReactNode;
};

function tabIsActive(pathname: string, tab: HubTab): boolean {
  const also = (tab.alsoMatch || []).some((p) =>
    tab.exact ? pathname === p : pathname === p || pathname.startsWith(`${p}/`),
  );
  return tab.exact
    ? pathname === tab.href || also
    : pathname === tab.href || pathname.startsWith(`${tab.href}/`) || also;
}

function HubTabBar({ tabs, pathname }: { tabs: HubTab[]; pathname: string }) {
  return (
    <div className="flex items-center gap-1 overflow-x-auto border-b border-line">
      {tabs.map((tab) => {
        const active = tabIsActive(pathname, tab);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            className={`relative shrink-0 rounded-[6px] px-3.5 py-2.5 text-sm transition ${
              active
                ? "bg-bg-muted font-semibold text-text"
                : "font-normal text-text-muted hover:text-text"
            }`}
          >
            {tab.label}
            {active ? (
              <span className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-text" />
            ) : null}
          </Link>
        );
      })}
    </div>
  );
}

/** Isolated so usePathname() sits under Suspense and does not block prerender. */
function HubTabBarLive({ tabs }: { tabs: HubTab[] }) {
  const pathname = usePathname() || "";
  return <HubTabBar tabs={tabs} pathname={pathname} />;
}

export function HubShell({ title, subtitle, tabs, actions, children }: Props) {
  return (
    <div className="space-y-4 pb-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="display text-[20px] font-medium tracking-tight text-text md:text-[22px]">
            {title}
          </h1>
          {subtitle ? (
            <p className="mt-1 max-w-2xl text-sm text-text-muted">{subtitle}</p>
          ) : null}
        </div>
        {actions ? (
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        ) : null}
      </div>

      <Suspense fallback={<HubTabBar tabs={tabs} pathname="" />}>
        <HubTabBarLive tabs={tabs} />
      </Suspense>

      <Panel className="overflow-hidden p-0">{children}</Panel>
    </div>
  );
}
