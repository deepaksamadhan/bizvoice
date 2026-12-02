"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { DealsIndexClient } from "@/app/app/deals/DealsIndexClient";
import {
  dealsViewPath,
  isDealLayout,
  isDealView,
} from "@/lib/crm/dealsPaths";

function SalesDealsViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "board";

  const valid = isDealView(viewParam) && isDealLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(dealsViewPath("all", "board", { surface: "sales" }));
    }
  }, [valid, router]);

  if (!valid) {
    return <p className="p-6 text-sm text-text-muted">Redirecting…</p>;
  }

  return (
    <DealsIndexClient
      view={viewParam}
      layout={layoutParam}
      surface="sales"
    />
  );
}

export default function SalesDealsViewsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading deals…</p>}
    >
      <SalesDealsViewsInner />
    </Suspense>
  );
}
