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

/** Legacy `/app/leads` → HubSpot-style `/app/leads/views/{view}/{list|board}` */
function LeadsRedirectInner() {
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
    router.replace(leadsViewPath(view, layout, { create, surface: "crm" }));
  }, [router, searchParams]);

  return <p className="p-6 text-sm text-text-muted">Loading leads…</p>;
}

export default function LeadsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading leads…</p>}
    >
      <LeadsRedirectInner />
    </Suspense>
  );
}
