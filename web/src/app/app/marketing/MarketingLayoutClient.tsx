"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";
import { ChevronDown } from "lucide-react";
import { HubShell } from "@/components/hub/HubShell";
import { CreateCampaignDialog } from "@/components/marketing/CreateCampaignDialog";
import { MARKETING_STUDIO_TABS } from "./tabs";

export function MarketingLayoutClient({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [createOpen, setCreateOpen] = useState(false);
  const [createMenu, setCreateMenu] = useState(false);

  const isWorkspace =
    pathname?.startsWith("/app/marketing/campaigns/") &&
    pathname !== "/app/marketing/campaigns";

  if (isWorkspace) {
    return <>{children}</>;
  }

  return (
    <>
      <HubShell
        title="Marketing Studio"
        subtitle="Create, collaborate, and improve campaign performance."
        tabs={MARKETING_STUDIO_TABS}
        actions={
          <div className="relative">
            <button
              type="button"
              onClick={() => setCreateMenu((v) => !v)}
              className="inline-flex h-9 items-center gap-1 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
            >
              Create
              <ChevronDown className="h-4 w-4" />
            </button>
            {createMenu ? (
              <div className="absolute right-0 z-20 mt-1 w-56 rounded-[8px] border border-line bg-white py-1 shadow-lg">
                <button
                  type="button"
                  className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                  onClick={() => {
                    setCreateMenu(false);
                    setCreateOpen(true);
                  }}
                >
                  Create campaign
                </button>
                <button
                  type="button"
                  className="block w-full px-3 py-2 text-left text-sm hover:bg-bg-muted"
                  onClick={() => {
                    setCreateMenu(false);
                    setCreateOpen(true);
                  }}
                >
                  Generate campaign with AI
                </button>
                <div className="my-1 border-t border-line" />
                <p className="px-3 py-1 text-[11px] uppercase tracking-wide text-text-soft">
                  Assets
                </p>
                {["Email", "Landing page", "Form", "WhatsApp message"].map((label) => (
                  <button
                    key={label}
                    type="button"
                    className="block w-full px-3 py-2 text-left text-sm text-text-muted hover:bg-bg-muted"
                    onClick={() => {
                      setCreateMenu(false);
                      setCreateOpen(true);
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        }
      >
        {children}
      </HubShell>
      <CreateCampaignDialog open={createOpen} onClose={() => setCreateOpen(false)} />
    </>
  );
}
