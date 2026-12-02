"use client";

import { Loader2, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui";
import { SlideOver } from "../SlideOver";

export type PickerOption = { id: string; title: string; subtitle?: string | null };

export type PickerField = {
  key: string;
  label: string;
  placeholder?: string;
  required?: boolean;
  type?: "text" | "number" | "date";
};

type Props = {
  open: boolean;
  onClose: () => void;
  /** Singular object name, e.g. "company", "deal", "ticket". */
  objectLabel: string;
  onSearch: (q: string) => Promise<PickerOption[]>;
  /** Ids already associated (shown disabled). */
  linkedIds?: string[];
  onLink: (id: string, opts: { is_primary: boolean; label: string }) => Promise<void>;
  createFields: PickerField[];
  onCreate: (values: Record<string, string>, opts: { is_primary: boolean; label: string }) => Promise<void>;
  /** Show the "Primary" checkbox + association label input (companies). */
  withPrimary?: boolean;
};

const inputClass =
  "mt-1 h-10 w-full rounded-[6px] border border-line-strong bg-white px-3 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/15";

/** HubSpot "Add existing / Create new" association slide-over. */
export function AssociationPicker(props: Props) {
  if (!props.open) return null;
  return <PickerBody {...props} />;
}

function PickerBody({
  open,
  onClose,
  objectLabel,
  onSearch,
  linkedIds = [],
  onLink,
  createFields,
  onCreate,
  withPrimary,
}: Props) {
  const [mode, setMode] = useState<"existing" | "new">("existing");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PickerOption[]>([]);
  const [searching, setSearching] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [isPrimary, setIsPrimary] = useState(false);
  const [label, setLabel] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (mode !== "existing") return;
    let cancelled = false;
    const t = setTimeout(() => {
      void onSearch(query.trim())
        .then((r) => !cancelled && setResults(r))
        .catch(() => !cancelled && setResults([]))
        .finally(() => !cancelled && setSearching(false));
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [mode, query, onSearch]);

  const canCreate = createFields.every((f) => !f.required || values[f.key]?.trim());

  async function submit() {
    setSaving(true);
    setError(null);
    try {
      const opts = { is_primary: isPrimary, label: label.trim() };
      if (mode === "existing") {
        if (!selected) return;
        await onLink(selected, opts);
      } else {
        await onCreate(values, opts);
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save association");
    } finally {
      setSaving(false);
    }
  }

  return (
    <SlideOver
      open={open}
      title={`Add ${objectLabel}`}
      onClose={onClose}
      footer={
        <div className="flex items-center gap-2">
          <Button
            disabled={saving || (mode === "existing" ? !selected : !canCreate)}
            onClick={() => void submit()}
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            {mode === "existing" ? "Save" : `Create ${objectLabel}`}
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
        </div>
      }
    >
      <div className="mb-4 flex gap-1 rounded-full bg-bg-muted p-1">
        {(["existing", "new"] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => {
              setMode(m);
              if (m === "existing") setSearching(true);
            }}
            className={`flex-1 rounded-full px-3 py-1.5 text-sm transition ${
              mode === m ? "bg-white text-text shadow-sm" : "text-text-muted"
            }`}
          >
            {m === "existing" ? "Add existing" : "Create new"}
          </button>
        ))}
      </div>

      {mode === "existing" ? (
        <div className="space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted" />
            <input
              className={`${inputClass} mt-0 pl-9`}
              placeholder={`Search ${objectLabel}s`}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setSearching(true);
              }}
              autoFocus
            />
          </div>
          {searching ? (
            <p className="flex items-center gap-2 text-sm text-text-muted">
              <Loader2 className="h-4 w-4 animate-spin" /> Searching…
            </p>
          ) : results.length === 0 ? (
            <p className="text-sm text-text-muted">No {objectLabel}s found.</p>
          ) : (
            <ul className="max-h-[50vh] space-y-1 overflow-y-auto">
              {results.map((r) => {
                const linked = linkedIds.includes(r.id);
                return (
                  <li key={r.id}>
                    <label
                      className={`flex cursor-pointer items-start gap-2 rounded-[6px] px-2 py-2 hover:bg-bg-muted ${
                        linked ? "opacity-50" : ""
                      }`}
                    >
                      <input
                        type="radio"
                        name="association"
                        className="mt-1 accent-[var(--primary)]"
                        disabled={linked}
                        checked={selected === r.id}
                        onChange={() => setSelected(r.id)}
                      />
                      <span className="min-w-0">
                        <span className="block truncate text-sm text-text">{r.title}</span>
                        {r.subtitle || linked ? (
                          <span className="block truncate text-xs text-text-muted">
                            {linked ? "Already associated" : r.subtitle}
                          </span>
                        ) : null}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {createFields.map((f) => (
            <label key={f.key} className="block text-sm text-text">
              {f.label}
              {f.required ? <span className="text-alert"> *</span> : null}
              <input
                type={f.type ?? "text"}
                className={inputClass}
                placeholder={f.placeholder}
                value={values[f.key] ?? ""}
                onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
              />
            </label>
          ))}
        </div>
      )}

      {withPrimary ? (
        <div className="mt-5 space-y-3 border-t border-line pt-4">
          <label className="flex items-center gap-2 text-sm text-text">
            <input
              type="checkbox"
              className="accent-[var(--primary)]"
              checked={isPrimary}
              onChange={(e) => setIsPrimary(e.target.checked)}
            />
            Set as primary {objectLabel}
          </label>
          <label className="block text-sm text-text">
            Association label
            <input
              className={inputClass}
              placeholder="e.g. Billing contact"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </label>
        </div>
      ) : null}

      {error ? <p className="mt-3 text-sm text-alert">{error}</p> : null}
    </SlideOver>
  );
}
