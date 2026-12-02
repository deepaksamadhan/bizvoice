"use client";

import { ChevronDown, Settings2 } from "lucide-react";
import { useEffect, useMemo, useState, type ComponentProps } from "react";
import { ActionMenu, type MenuItem } from "./ActionMenu";
import { PropertyField } from "./PropertyField";

export type KeyField = ComponentProps<typeof PropertyField> & {
  key: string;
  /** Hidden until enabled in the settings popover. */
  defaultHidden?: boolean;
};

type Props = {
  title?: string;
  fields: KeyField[];
  /** localStorage key for the visible-property selection. */
  storageKey: string;
  menu?: MenuItem[];
};

function defaultHiddenKeys(fields: KeyField[]): Set<string> {
  return new Set(fields.filter((f) => f.defaultHidden).map((f) => f.key));
}

/** Collapsible "Key information" card with per-user visible-property settings. */
export function KeyInfoCard({ title = "Key information", fields, storageKey, menu }: Props) {
  const [open, setOpen] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  // Defaults only on first paint to avoid SSR/client hydration mismatch.
  const [hidden, setHidden] = useState<Set<string>>(() => defaultHiddenKeys(fields));

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(storageKey);
      if (raw) setHidden(new Set(JSON.parse(raw) as string[]));
    } catch {
      /* ignore corrupt storage */
    }
  }, [storageKey]);

  const visible = useMemo(() => fields.filter((f) => !hidden.has(f.key)), [fields, hidden]);

  function toggle(key: string) {
    const next = new Set(hidden);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setHidden(next);
    try {
      window.localStorage.setItem(storageKey, JSON.stringify([...next]));
    } catch {
      /* storage full or disabled */
    }
  }

  return (
    <section className="card p-0">
      <header className="flex items-center gap-1 px-4 py-3">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
        >
          <ChevronDown
            className={`h-4 w-4 shrink-0 text-text transition ${open ? "" : "-rotate-90"}`}
          />
          <span className="truncate text-base text-text">{title}</span>
        </button>
        {menu?.length ? <ActionMenu items={menu} /> : null}
        <div className="relative">
          <button
            type="button"
            onClick={() => setSettingsOpen((v) => !v)}
            className="inline-flex h-7 w-7 items-center justify-center rounded-full text-text-muted hover:bg-bg-muted hover:text-text"
            aria-label="Choose visible properties"
          >
            <Settings2 className="h-4 w-4" />
          </button>
          {settingsOpen ? (
            <div className="absolute top-full right-0 z-40 mt-1 w-56 rounded-[6px] border border-line bg-white p-2 shadow-[var(--shadow)]">
              <p className="px-1 pb-1.5 text-xs text-text-muted">Show properties</p>
              {fields.map((f) => (
                <label
                  key={f.key}
                  className="flex cursor-pointer items-center gap-2 rounded-[6px] px-1 py-1.5 text-sm text-text hover:bg-bg-muted"
                >
                  <input
                    type="checkbox"
                    className="accent-[var(--primary)]"
                    checked={!hidden.has(f.key)}
                    onChange={() => toggle(f.key)}
                  />
                  {f.label}
                </label>
              ))}
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                className="mt-1 w-full rounded-full bg-primary py-1.5 text-xs text-white"
              >
                Done
              </button>
            </div>
          ) : null}
        </div>
      </header>
      {open ? (
        <div className="divide-y divide-line/60 border-t border-line px-4 pb-2">
          {visible.length === 0 ? (
            <p className="py-3 text-xs text-text-muted">
              All properties are hidden — use the settings button to pick some.
            </p>
          ) : (
            visible.map((field) => {
              const { key, ...props } = field;
              delete props.defaultHidden;
              return <PropertyField key={key} {...props} />;
            })
          )}
        </div>
      ) : null}
    </section>
  );
}
