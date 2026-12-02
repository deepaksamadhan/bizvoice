import { Suspense } from "react";
import TicketDetailClient from "./TicketDetailClient";

export default function Page() {
  return (
    <Suspense
      fallback={
        <p className="text-sm font-medium text-text-muted">Loading ticket…</p>
      }
    >
      <TicketDetailClient />
    </Suspense>
  );
}
