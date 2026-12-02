"use client";

import { Check, Copy, Loader2, Pencil } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

export type PropertyOption = { value: string; label: string };

type Props = {
  label: string;
  value: string | null | undefined;
  /** Rendered value when not editing (defaults to the option label / raw value). */
  display?: ReactNode;
  type?: "text" | "email" | "tel" | "textarea" | "select" | "readonly";
  options?: PropertyOption[];
  placeholder?: string;
  /** Allow choosing "no value" for select fields. */
  clearable?: boolean;
  onSave?: (next: string | null) => Promise<void> | void;
};

/** HubSpot inline-edit property: hover pencil, click to edit, Enter/blur saves, Esc cancels. */
export function PropertyField({
  label,
  value,
  display,
  type = "text",
  options,
  placeholder = "—",
  clearable = true,
  onSave,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value ?? "");
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const inputRef = useRef<HTMLInputElement & HTMLTextAreaElement & HTMLSelectElement>(null);
  const readonly = type === "readonly" || !onSave;

  useEffect(() => {
    if (editing) inputRef.current?.focus();
  }, [editing]);

  function startEdit() {
    setDraft(value ?? "");
    setEditing(true);
  }

  async function commit(next = draft) {
    const normalized = next.trim() === "" ? null : next.trim();
    if ((normalized ?? "") === (value ?? "")) {
      setEditing(false);
      return;
    }
    setSaving(true);
    try {
      await onSave?.(normalized);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  }

  function cancel() {
    setDraft(value ?? "");
    setEditing(false);
  }

  async function copyValue() {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      /* clipboard unavailable */
    }
  }

  const shown =
    display ??
    (type === "select"
      ? options?.find((o) => o.value === value)?.label ?? value
      : value);

  const inputClass =
    "w-full rounded-[6px] border border-primary bg-white px-2 py-1.5 text-sm text-text outline-none ring-2 ring-primary/15";

  return (
    <div className="group py-2">
      <div className="text-xs text-text-muted">{label}</div>
      {editing ? (
        <div className="mt-1 flex items-center gap-1.5">
          {type === "select" ? (
            <select
              ref={inputRef}
              className={inputClass}
              value={draft}
              disabled={saving}
              onChange={(e) => {
                setDraft(e.target.value);
                void commit(e.target.value);
              }}
              onBlur={() => !saving && cancel()}
              onKeyDown={(e) => e.key === "Escape" && cancel()}
            >
              {clearable ? <option value="">{placeholder}</option> : null}
              {options?.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          ) : type === "textarea" ? (
            <textarea
              ref={inputRef}
              className={`${inputClass} min-h-[72px]`}
              value={draft}
              disabled={saving}
              onChange={(e) => setDraft(e.target.value)}
              onBlur={() => void commit()}
              onKeyDown={(e) => {
                if (e.key === "Escape") cancel();
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void commit();
              }}
            />
          ) : (
            <input
              ref={inputRef}
              type={type === "email" ? "email" : type === "tel" ? "tel" : "text"}
              className={inputClass}
              value={draft}
              disabled={saving}
              onChange={(e) => setDraft(e.target.value)}
              onBlur={() => void commit()}
              onKeyDown={(e) => {
                if (e.key === "Enter") void commit();
                if (e.key === "Escape") cancel();
              }}
            />
          )}
          {saving ? <Loader2 className="h-4 w-4 shrink-0 animate-spin text-text-muted" /> : null}
        </div>
      ) : (
        <div className="mt-0.5 flex min-h-[28px] items-center gap-1">
          <button
            type="button"
            disabled={readonly}
            onClick={startEdit}
            className={`min-w-0 flex-1 truncate rounded-[6px] px-1 py-0.5 -mx-1 text-left text-sm ${
              readonly ? "cursor-default" : "hover:bg-bg-muted"
            } ${shown ? "text-text" : "text-text-muted"}`}
          >
            {shown || placeholder}
          </button>
          {value ? (
            <button
              type="button"
              onClick={() => void copyValue()}
              className="hidden h-6 w-6 shrink-0 items-center justify-center rounded-full text-text-muted hover:bg-bg-muted group-hover:inline-flex"
              aria-label={`Copy ${label}`}
            >
              {copied ? <Check className="h-3.5 w-3.5 text-green" /> : <Copy className="h-3.5 w-3.5" />}
            </button>
          ) : null}
          {!readonly ? (
            <button
              type="button"
              onClick={startEdit}
              className="hidden h-6 w-6 shrink-0 items-center justify-center rounded-full text-text-muted hover:bg-bg-muted group-hover:inline-flex"
              aria-label={`Edit ${label}`}
            >
              <Pencil className="h-3.5 w-3.5" />
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
}
