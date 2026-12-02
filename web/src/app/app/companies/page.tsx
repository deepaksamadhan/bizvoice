"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  companiesViewPath,
  isCompanyLayout,
  isCompanyView,
  type CompanyLayoutId,
  type CompanyViewId,
} from "@/lib/crm/companiesPaths";

/** Legacy `/app/companies` → HubSpot-style `/app/companies/views/{view}/{list|board}` */
function CompaniesRedirectInner() {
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
    const view: CompanyViewId = isCompanyView(rawView) ? rawView : "all";
    const layout: CompanyLayoutId = isCompanyLayout(rawLayout)
      ? rawLayout
      : "list";
    const create = searchParams.get("create") === "1";
    router.replace(companiesViewPath(view, layout, { create }));
  }, [router, searchParams]);

  return (
    <p className="p-6 text-sm text-text-muted">Loading companies…</p>
  );
}

export default function CompaniesPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading companies…</p>
      }
    >
      <CompaniesRedirectInner />
    </Suspense>
  );
}
