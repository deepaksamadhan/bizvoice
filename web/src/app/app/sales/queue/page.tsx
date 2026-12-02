"use client";

import { Suspense } from "react";
import QueueClient from "./QueueClient";

export default function SalesQueuePage() {
  return (
    <Suspense
      fallback={
        <p className="p-5 text-sm text-text-soft">Loading prospecting queue…</p>
      }
    >
      <QueueClient />
    </Suspense>
  );
}
