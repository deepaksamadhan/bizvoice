"use client";

import { useMemo, useState } from "react";
import { Upload } from "lucide-react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import { importContactsCsv } from "@/lib/api/crm";

type Props = {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
  onError: (message: string) => void;
};

const TARGET_FIELDS = [
  { id: "full_name", label: "Name", required: false },
  { id: "first_name", label: "First name", required: false },
  { id: "last_name", label: "Last name", required: false },
  { id: "email", label: "Email", required: false },
  { id: "phone_e164", label: "Phone", required: false },
  { id: "company", label: "Company", required: false },
  { id: "lifecycle_status", label: "Lifecycle stage", required: false },
  { id: "lead_status", label: "Lead status", required: false },
  { id: "job_title", label: "Job title", required: false },
  { id: "city", label: "City", required: false },
  { id: "notes", label: "Notes", required: false },
] as const;

type TargetId = (typeof TARGET_FIELDS)[number]["id"];

const HUBSPOT_ALIASES: Record<TargetId, string[]> = {
  full_name: ["full_name", "name", "contact name", "contactname"],
  first_name: ["first_name", "first name", "firstname"],
  last_name: ["last_name", "last name", "lastname"],
  email: ["email", "e-mail", "email address"],
  phone_e164: ["phone_e164", "phone", "phone number", "phonenumber", "mobile"],
  company: ["company", "primary company", "company name"],
  lifecycle_status: [
    "lifecycle_status",
    "lifecycle stage",
    "lifecyclestage",
    "lifecycle",
  ],
  lead_status: ["lead_status", "lead status", "leadstatus"],
  job_title: ["job_title", "job title", "title"],
  city: ["city"],
  notes: ["notes", "description", "body"],
};

function parseCsv(text: string): { headers: string[]; rows: string[][] } {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((l) => l.length);
  if (!lines.length) return { headers: [], rows: [] };
  const split = (line: string) => {
    const cells: string[] = [];
    let cur = "";
    let inQ = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQ && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else inQ = !inQ;
      } else if (ch === "," && !inQ) {
        cells.push(cur);
        cur = "";
      } else cur += ch;
    }
    cells.push(cur);
    return cells;
  };
  const headers = split(lines[0]).map((h) => h.trim());
  const rows = lines.slice(1).map(split);
  return { headers, rows };
}

function guessMapping(headers: string[]): Record<TargetId, string> {
  const map = {} as Record<TargetId, string>;
  const lower = headers.map((h) => h.toLowerCase().trim());
  for (const field of TARGET_FIELDS) {
    const aliases = HUBSPOT_ALIASES[field.id];
    const idx = lower.findIndex((h) => aliases.includes(h));
    map[field.id] = idx >= 0 ? headers[idx] : "";
  }
  return map;
}

function buildMappedCsv(
  headers: string[],
  rows: string[][],
  mapping: Record<TargetId, string>,
): Blob {
  const outHeaders = TARGET_FIELDS.map((f) => f.id);
  const colIndex = (src: string) => headers.indexOf(src);
  const lines = [
    outHeaders.join(","),
    ...rows.map((row) =>
      outHeaders
        .map((field) => {
          const src = mapping[field as TargetId];
          const idx = src ? colIndex(src) : -1;
          const val = idx >= 0 ? row[idx] ?? "" : "";
          return `"${String(val).replace(/"/g, '""')}"`;
        })
        .join(","),
    ),
  ];
  return new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
}

export function ImportContactsDrawer({
  open,
  onClose,
  onImported,
  onError,
}: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [headers, setHeaders] = useState<string[]>([]);
  const [previewRows, setPreviewRows] = useState<string[][]>([]);
  const [mapping, setMapping] = useState<Record<TargetId, string>>(
    () =>
      Object.fromEntries(TARGET_FIELDS.map((f) => [f.id, ""])) as Record<
        TargetId,
        string
      >,
  );
  const [step, setStep] = useState<"upload" | "map">("upload");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  function reset() {
    setFile(null);
    setHeaders([]);
    setPreviewRows([]);
    setMapping(
      Object.fromEntries(TARGET_FIELDS.map((f) => [f.id, ""])) as Record<
        TargetId,
        string
      >,
    );
    setStep("upload");
    setResult(null);
    setLocalError(null);
  }

  async function onFile(f: File | null) {
    setFile(f);
    setResult(null);
    setLocalError(null);
    if (!f) {
      setHeaders([]);
      setPreviewRows([]);
      setStep("upload");
      return;
    }
    try {
      const text = await f.text();
      const parsed = parseCsv(text);
      if (!parsed.headers.length) {
        setLocalError("CSV has no header row.");
        return;
      }
      setHeaders(parsed.headers);
      setPreviewRows(parsed.rows.slice(0, 5));
      setMapping(guessMapping(parsed.headers));
      setStep("map");
    } catch {
      setLocalError("Could not read CSV.");
    }
  }

  const canImport = Boolean(
    mapping.full_name ||
      mapping.first_name ||
      mapping.last_name ||
      mapping.email ||
      mapping.phone_e164,
  );

  const previewMapped = useMemo(() => {
    if (!previewRows.length) return [];
    return previewRows.map((row) => {
      const obj: Record<string, string> = {};
      for (const f of TARGET_FIELDS) {
        const src = mapping[f.id];
        const idx = src ? headers.indexOf(src) : -1;
        obj[f.id] = idx >= 0 ? row[idx] ?? "" : "";
      }
      return obj;
    });
  }, [previewRows, mapping, headers]);

  async function onSubmit() {
    if (!file || !canImport) {
      setLocalError("Map at least a name, email, or phone column.");
      return;
    }
    setBusy(true);
    setResult(null);
    setLocalError(null);
    try {
      const text = await file.text();
      const parsed = parseCsv(text);
      const blob = buildMappedCsv(parsed.headers, parsed.rows, mapping);
      const mapped = new File([blob], file.name || "contacts.csv", {
        type: "text/csv",
      });
      const res = await importContactsCsv(mapped);
      setResult(
        `Imported ${res.created} contact${res.created === 1 ? "" : "s"}${
          res.error_count
            ? ` (${res.error_count} row error${res.error_count === 1 ? "" : "s"})`
            : ""
        }.`,
      );
      onImported();
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Import failed";
      setLocalError(msg);
      onError(msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SlideOver
      open={open}
      title="Import contacts"
      onClose={() => {
        reset();
        onClose();
      }}
      footer={
        <div className="flex flex-wrap items-center gap-2">
          {step === "map" ? (
            <Button disabled={busy || !canImport} onClick={() => void onSubmit()}>
              {busy ? "Importing…" : "Import"}
            </Button>
          ) : null}
          <Button
            variant="ghost"
            onClick={() => {
              reset();
              onClose();
            }}
            disabled={busy}
          >
            Close
          </Button>
        </div>
      }
    >
      <div className="space-y-4 text-sm">
        <p className="text-text-muted">
          Upload a UTF-8 CSV (HubSpot export friendly). Map columns, then import.
        </p>

        <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-[8px] border border-dashed border-line-strong bg-bg-muted/40 px-4 py-10 text-center transition hover:border-primary hover:bg-primary-soft/40">
          <Upload className="h-5 w-5 text-text-soft" />
          <span className="font-medium text-text">
            {file ? file.name : "Choose CSV file"}
          </span>
          <span className="text-xs text-text-soft">
            Click to browse · .csv only
          </span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            onChange={(e) => void onFile(e.target.files?.[0] || null)}
          />
        </label>

        {step === "map" ? (
          <div className="space-y-3">
            <h3 className="font-medium text-text">Column mapping</h3>
            {TARGET_FIELDS.map((f) => (
              <label key={f.id} className="flex flex-col gap-1">
                <span className="text-xs text-text-soft">{f.label}</span>
                <select
                  className="h-9 rounded-[6px] border border-line px-2"
                  value={mapping[f.id]}
                  onChange={(e) =>
                    setMapping((m) => ({ ...m, [f.id]: e.target.value }))
                  }
                >
                  <option value="">— Skip —</option>
                  {headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </label>
            ))}

            {previewMapped.length > 0 ? (
              <div>
                <h3 className="mb-2 font-medium text-text">Preview</h3>
                <div className="overflow-x-auto rounded-[6px] border border-line">
                  <table className="w-full min-w-[480px] text-left text-xs">
                    <thead>
                      <tr className="bg-bg-muted text-text-muted">
                        {TARGET_FIELDS.slice(0, 6).map((f) => (
                          <th key={f.id} className="px-2 py-1.5 font-normal">
                            {f.id}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {previewMapped.map((row, i) => (
                        <tr key={i} className="border-t border-line">
                          {TARGET_FIELDS.slice(0, 6).map((f) => (
                            <td
                              key={f.id}
                              className="max-w-[120px] truncate px-2 py-1.5"
                            >
                              {row[f.id] || "—"}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {localError ? (
          <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {localError}
          </p>
        ) : null}
        {result ? (
          <p className="rounded-[6px] border border-line bg-bg-muted px-3 py-2 text-sm text-text">
            {result}
          </p>
        ) : null}
      </div>
    </SlideOver>
  );
}
