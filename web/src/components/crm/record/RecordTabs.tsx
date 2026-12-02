"use client";

export type RecordTab = { id: string; label: string; count?: number };

type Props = {
  tabs: RecordTab[];
  active: string;
  onChange: (id: string) => void;
  size?: "lg" | "sm";
};

/**
 * HubSpot underline tabs on the canvas. Active indicator is an ::after bar
 * parked on the tablist border so labels never collide with the rule.
 */
export function RecordTabs({ tabs, active, onChange, size = "lg" }: Props) {
  return (
    <div role="tablist" className="flex items-end gap-5 border-b border-line">
      {tabs.map((tab) => {
        const on = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(tab.id)}
            className={[
              "relative shrink-0 whitespace-nowrap transition",
              size === "lg" ? "pb-3 pt-1 text-[15px] leading-5" : "pb-2.5 pt-1 text-sm leading-5",
              on
                ? "font-medium text-text after:absolute after:right-0 after:bottom-[-1px] after:left-0 after:h-[3px] after:rounded-t-[1px] after:bg-[#2D3E50]"
                : "font-normal text-text-muted hover:text-text",
            ].join(" ")}
          >
            {tab.label}
            {tab.count != null ? (
              <span className="text-text-muted"> ({tab.count})</span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
