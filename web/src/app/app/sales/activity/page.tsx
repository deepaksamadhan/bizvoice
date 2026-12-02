import { Suspense } from "react";
import ActivityClient from "./ActivityClient";

export default function SalesActivityFeedPage() {
  return (
    <Suspense
      fallback={
        <p className="p-5 text-sm text-text-soft">Loading activity feed…</p>
      }
    >
      <ActivityClient />
    </Suspense>
  );
}
