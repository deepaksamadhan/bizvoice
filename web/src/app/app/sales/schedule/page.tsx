import { Suspense } from "react";
import ScheduleClient from "./ScheduleClient";

export default function SalesSchedulePage() {
  return (
    <Suspense
      fallback={
        <p className="p-5 text-sm text-text-soft">Loading schedule…</p>
      }
    >
      <ScheduleClient />
    </Suspense>
  );
}
