import { Suspense } from "react";
import ContactDetailClient from "./ContactDetailClient";

export default function Page() {
  return (
    <Suspense
      fallback={
        <p className="text-sm font-medium text-text-muted">Loading contact…</p>
      }
    >
      <ContactDetailClient />
    </Suspense>
  );
}
