"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { TargetAccountsIndexClient } from "@/app/app/sales/target-accounts/TargetAccountsIndexClient";
import {
  isTargetAccountLayout,
  isTargetAccountView,
  targetAccountsViewPath,
} from "@/lib/crm/targetAccountsPaths";

function TargetAccountsViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "list";

  const valid =
    isTargetAccountView(viewParam) && isTargetAccountLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(targetAccountsViewPath("all", "list"));
    }
  }, [valid, router]);

  if (!valid) {
    return <p className="p-6 text-sm text-text-muted">Redirecting…</p>;
  }

  return (
    <TargetAccountsIndexClient view={viewParam} layout={layoutParam} />
  );
}

export default function TargetAccountsViewsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading target accounts…</p>
      }
    >
      <TargetAccountsViewsInner />
    </Suspense>
  );
}