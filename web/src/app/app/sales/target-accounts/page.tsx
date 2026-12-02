"use client";

import { Suspense, useEffect } from "react";
import { useRouter } from "next/navigation";
import { targetAccountsViewPath } from "@/lib/crm/targetAccountsPaths";

function TargetAccountsRedirectInner() {
  const router = useRouter();

  useEffect(() => {
    router.replace(targetAccountsViewPath("all", "list"));
  }, [router]);

  return (
    <p className="p-6 text-sm text-text-muted">Loading target accounts…</p>
  );
}

export default function TargetAccountsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading target accounts…</p>
      }
    >
      <TargetAccountsRedirectInner />
    </Suspense>
  );
}