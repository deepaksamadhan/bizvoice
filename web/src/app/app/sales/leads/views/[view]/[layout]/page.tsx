"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { LeadsIndexClient } from "@/app/app/leads/LeadsIndexClient";
import {
  isLeadLayout,
  isLeadView,
  leadsViewPath,
} from "@/lib/crm/leadsPaths";

function SalesLeadsViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "list";

  const valid = isLeadView(viewParam) && isLeadLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(leadsViewPath("all", "list", { surface: "sales" }));
    }
  }, [valid, router]);

  if (!valid) {
    return <p className="p-6 text-sm text-text-muted">Redirecting…</p>;
  }

  return (
    <LeadsIndexClient
      view={viewParam}
      layout={layoutParam}
      surface="sales"
    />
  );
}

export default function SalesLeadsViewsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading leads…</p>}
    >
      <SalesLeadsViewsInner />
    </Suspense>
  );
}