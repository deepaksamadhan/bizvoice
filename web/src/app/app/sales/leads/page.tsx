"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  isLeadLayout,
  isLeadView,
  leadsViewPath,
  type LeadLayoutId,
  type LeadViewId,
} from "@/lib/crm/leadsPaths";

/** Sales Leads tab → `/app/sales/leads/views/{view}/{list|board}` */
function SalesLeadsRedirectInner() {
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const rawView = searchParams.get("view") || "all";
    const rawLayout =
      searchParams.get("layout") === "board"
        ? "board"
        : searchParams.get("layout") === "table"
          ? "list"
          : "list";
    const view: LeadViewId = isLeadView(rawView) ? rawView : "all";
    const layout: LeadLayoutId = isLeadLayout(rawLayout) ? rawLayout : "list";
    const create = searchParams.get("create") === "1";
    router.replace(leadsViewPath(view, layout, { create, surface: "sales" }));
  }, [router, searchParams]);

  return <p className="p-6 text-sm text-text-muted">Loading leads…</p>;
}

export default function SalesLeadsTabPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading leads…</p>}
    >
      <SalesLeadsRedirectInner />
    </Suspense>
  );
}
