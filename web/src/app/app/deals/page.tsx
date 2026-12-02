"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  dealsViewPath,
  isDealLayout,
  isDealView,
  type DealLayoutId,
  type DealViewId,
} from "@/lib/crm/dealsPaths";

/** Legacy `/app/deals` → HubSpot-style `/app/deals/views/{view}/{list|board}` */
function DealsRedirectInner() {
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const rawView = searchParams.get("view") || "all";
    const rawLayout =
      searchParams.get("layout") === "list" ||
      searchParams.get("layout") === "table"
        ? "list"
        : searchParams.get("layout") === "board"
          ? "board"
          : "board";
    const view: DealViewId = isDealView(rawView) ? rawView : "all";
    const layout: DealLayoutId = isDealLayout(rawLayout) ? rawLayout : "board";
    const create = searchParams.get("create") === "1";
    router.replace(dealsViewPath(view, layout, { create, surface: "crm" }));
  }, [router, searchParams]);

  return <p className="p-6 text-sm text-text-muted">Loading deals…</p>;
}

export default function DealsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading deals…</p>}
    >
      <DealsRedirectInner />
    </Suspense>
  );
}
