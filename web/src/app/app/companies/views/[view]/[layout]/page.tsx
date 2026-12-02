"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { CompaniesIndexClient } from "@/app/app/companies/CompaniesIndexClient";
import {
  companiesViewPath,
  isCompanyLayout,
  isCompanyView,
} from "@/lib/crm/companiesPaths";

function CompaniesViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "list";

  const valid =
    isCompanyView(viewParam) && isCompanyLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(companiesViewPath("all", "list"));
    }
  }, [valid, router]);

  if (!valid) {
    return (
      <p className="p-6 text-sm text-text-muted">Redirecting…</p>
    );
  }

  return (
    <CompaniesIndexClient
      view={viewParam}
      layout={layoutParam}
      surface="crm"
    />
  );
}

export default function CompaniesViewsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading companies…</p>
      }
    >
      <CompaniesViewsInner />
    </Suspense>
  );
}
