"use client";

import { MessageCircle } from "lucide-react";
import { TopBar } from "@/components/TopBar";
import { IconButton } from "@/components/ui";

export function AppShell({
  sidebar,
  children,
}: {
  sidebar: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="app-canvas flex h-dvh max-h-dvh overflow-hidden bg-bg">
      {sidebar}
      <div className="relative z-[1] flex min-h-0 min-w-0 flex-1 flex-col bg-bg">
        <TopBar />
        <main className="relative min-h-0 flex-1 overflow-y-auto p-3 md:p-4">
          <div className="mx-auto h-full min-h-0 max-w-[1600px]">
            {children}
          </div>
        </main>
      </div>

      <IconButton
        className="fixed right-5 bottom-5 z-20 h-12 w-12 border-line-strong bg-white shadow-[var(--shadow)]"
        aria-label="Support"
      >
        <MessageCircle className="h-5 w-5" />
      </IconButton>
    </div>
  );
}
