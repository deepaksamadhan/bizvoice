"use client";

import { Plus } from "lucide-react";

export type CrmViewTab = {
  id: string;
  label: string;
};

type Props = {
  tabs: CrmViewTab[];
  activeId: string;
  onChange: (id: string) => void;
  onAdd?: () => void;
  trailing?: React.ReactNode;
};

export function CrmViewTabs({ tabs, activeId, onChange, onAdd, trailing }: Props) {
  return (
    <div className="flex items-center gap-1 border-b border-line">
      <div className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
        {tabs.map((tab) => {
          const active = tab.id === activeId;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onChange(tab.id)}
              className={`relative shrink-0 rounded-[6px] px-3.5 py-2.5 text-sm transition ${
                active
                  ? "bg-bg-muted font-semibold text-text"
                  : "font-normal text-text-muted hover:text-text"
              }`}
            >
              {tab.label}
              {active ? (
                <span className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-text" />
              ) : null}
            </button>
          );
        })}
      </div>
      {trailing}
      {onAdd ? (
        <button
          type="button"
          onClick={onAdd}
          className="ml-1 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] text-text-soft transition hover:bg-bg-muted hover:text-text"
          aria-label="Add view"
        >
          <Plus className="h-4 w-4" />
        </button>
      ) : null}
    </div>
  );
}
