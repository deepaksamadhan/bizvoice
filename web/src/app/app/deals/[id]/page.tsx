import { Suspense } from "react";
import DealDetailClient from "./DealDetailClient";

export default function Page() {
  return (
    <Suspense
      fallback={
        <p className="text-sm font-medium text-text-muted">Loading deal…</p>
      }
    >
      <DealDetailClient />
    </Suspense>
  );
}
