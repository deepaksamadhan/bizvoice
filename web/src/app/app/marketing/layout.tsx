import { Suspense } from "react";
import { MarketingLayoutClient } from "./MarketingLayoutClient";

export default function MarketingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <Suspense fallback={<>{children}</>}>
      <MarketingLayoutClient>{children}</MarketingLayoutClient>
    </Suspense>
  );
}
