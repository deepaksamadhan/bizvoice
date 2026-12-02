"use client";

import { Suspense, useEffect } from "react";
import { useRouter } from "next/navigation";
import { sequencesViewPath } from "@/lib/crm/sequencesPaths";

function SequencesRedirectInner() {
  const router = useRouter();

  useEffect(() => {
    router.replace(sequencesViewPath("all", "list"));
  }, [router]);

  return (
    <p className="p-6 text-sm text-text-muted">Loading sequences…</p>
  );
}

export default function SalesSequencesPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading sequences…</p>
      }
    >
      <SequencesRedirectInner />
    </Suspense>
  );
}