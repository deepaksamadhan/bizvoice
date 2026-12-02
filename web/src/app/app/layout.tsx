import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { AuthGate } from "@/components/AuthGate";
import { Sidebar } from "@/components/Sidebar";

function SidebarFallback() {
  return (
    <aside className="relative z-20 h-screen w-[260px] shrink-0 bg-bg-sidebar" />
  );
}

export default function ConsoleLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Suspense for usePathname must be created in this Server Component.
  // AuthGate always keeps `{children}` mounted (CSS-hidden while gated).
  return (
    <AuthGate>
      <AppShell
        sidebar={
          <Suspense fallback={<SidebarFallback />}>
            <Sidebar />
          </Suspense>
        }
      >
        {children}
      </AppShell>
    </AuthGate>
  );
}
