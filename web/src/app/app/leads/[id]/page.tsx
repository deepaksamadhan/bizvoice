import { Suspense } from "react";
import LeadDetailClient from "./LeadDetailClient";

export default function Page() {
  return (
    <Suspense
      fallback={
        <p className="text-sm font-medium text-text-muted">Loading lead…</p>
      }
    >
      <LeadDetailClient />
    </Suspense>
  );
}
