import { Suspense } from "react";
import Link from "next/link";
import { HubShell, type HubTab } from "@/components/hub/HubShell";

const TABS: HubTab[] = [
  { href: "/app/sales", label: "Summary", exact: true },
  { href: "/app/sales/companies", label: "Companies" },
  { href: "/app/sales/leads", label: "Leads" },
  { href: "/app/sales/deals", label: "Deals" },
  { href: "/app/sales/tasks", label: "Tasks" },
  { href: "/app/sales/schedule", label: "Schedule" },
  { href: "/app/sales/activity", label: "Feed" },
  { href: "/app/sales/insights", label: "Insights" },
  { href: "/app/sales/dashboard", label: "Dashboard" },
  { href: "/app/sales/queue", label: "Queue" },
  { href: "/app/sales/sequences", label: "Sequences" },
  { href: "/app/sales/target-accounts", label: "Target accounts" },
];

function SalesActions() {
  return (
    <>
      <Link
        href="/app/sales/queue"
        className="inline-flex h-9 items-center rounded-full border border-line-strong bg-white px-4 text-sm text-text hover:bg-bg-muted"
      >
        Start tasks
      </Link>
      <Link
        href="/app/sales/tasks/views/all/list?create=1"
        className="inline-flex h-9 items-center rounded-full border border-line-strong bg-white px-4 text-sm text-text hover:bg-bg-muted"
      >
        Create task
      </Link>
      <Link
        href="/app/sales/deals/views/all/board"
        className="inline-flex h-9 items-center rounded-full bg-primary px-4 text-sm font-bold text-white"
      >
        Open deals
      </Link>
    </>
  );
}

export default function SalesLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Suspense must be created in this Server Component so usePathname()
  // inside HubShell does not block prerender.
  return (
    <Suspense
      fallback={
        <HubShell
          title="Sales Workspace"
          subtitle="Review activities, manage records and tasks, and keep track of meetings."
          tabs={TABS}
          actions={<SalesActions />}
        >
          {children}
        </HubShell>
      }
    >
      <HubShell
        title="Sales Workspace"
        subtitle="Review activities, manage records and tasks, and keep track of meetings."
        tabs={TABS}
        actions={<SalesActions />}
      >
        {children}
      </HubShell>
    </Suspense>
  );
}
