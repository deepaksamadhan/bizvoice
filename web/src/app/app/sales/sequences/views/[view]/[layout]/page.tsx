"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { SequencesIndexClient } from "@/app/app/sales/sequences/SequencesIndexClient";
import {
  isSequenceLayout,
  isSequenceView,
  sequencesViewPath,
} from "@/lib/crm/sequencesPaths";

function SequencesViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "list";

  const valid = isSequenceView(viewParam) && isSequenceLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(sequencesViewPath("all", "list"));
    }
  }, [valid, router]);

  if (!valid) {
    return <p className="p-6 text-sm text-text-muted">Redirecting…</p>;
  }

  return <SequencesIndexClient view={viewParam} layout={layoutParam} />;
}

export default function SequencesViewsPage() {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-text-muted">Loading sequences…</p>
      }
    >
      <SequencesViewsInner />
    </Suspense>
  );
}