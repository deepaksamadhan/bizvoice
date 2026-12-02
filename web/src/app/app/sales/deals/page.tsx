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

/** Sales Deals tab → `/app/sales/deals/views/{view}/{list|board}` */
function SalesDealsRedirectInner() {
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
    router.replace(dealsViewPath(view, layout, { create, surface: "sales" }));
  }, [router, searchParams]);

  return <p className="p-6 text-sm text-text-muted">Loading deals…</p>;
}

export default function SalesDealsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading deals…</p>}
    >
      <SalesDealsRedirectInner />
    </Suspense>
  );
}
