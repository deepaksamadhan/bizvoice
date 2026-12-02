"use client";

import { Download, FileImage, FileSpreadsheet, FileText, File as FileIcon, Loader2, Trash2, Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import type { ContactAttachment } from "@/lib/api/crm";
import { formatBytes, formatDate } from "@/lib/crm/format";
import { AssociationCard } from "./AssociationCard";

const MAX_BYTES = 10 * 1024 * 1024;

type Props = {
  items: ContactAttachment[];
  onUpload: (file: File) => Promise<void>;
  onDownload: (item: ContactAttachment) => Promise<void>;
  onDelete: (item: ContactAttachment) => Promise<void>;
};

function iconFor(type: string | null) {
  if (!type) return <FileIcon className="h-4 w-4" />;
  if (type.startsWith("image/")) return <FileImage className="h-4 w-4" />;
  if (type.includes("sheet") || type.includes("excel") || type === "text/csv")
    return <FileSpreadsheet className="h-4 w-4" />;
  if (type === "application/pdf" || type.startsWith("text/") || type.includes("word"))
    return <FileText className="h-4 w-4" />;
  return <FileIcon className="h-4 w-4" />;
}

/** Attachments sidebar card with drag-and-drop upload, download and delete. */
export function AttachmentsCard({ items, onUpload, onDownload, onDelete }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleFiles(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        if (file.size > MAX_BYTES) {
          setError(`${file.name} is larger than 10 MB`);
          continue;
        }
        await onUpload(file);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    void handleFiles(e.dataTransfer.files);
  }

  return (
    <AssociationCard
      title="Attachments"
      count={items.length}
      items={[]}
      emptyLabel=""
      onAdd={() => inputRef.current?.click()}
      defaultOpen={items.length > 0}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => void handleFiles(e.target.files)}
      />
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center gap-1 rounded-[6px] border border-dashed px-3 py-4 text-center text-xs transition ${
          dragging ? "border-primary bg-primary-soft text-primary" : "border-line-strong text-text-muted hover:bg-bg-muted"
        }`}
      >
        {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
        {uploading ? "Uploading…" : "Drop files here or click to upload (max 10 MB)"}
      </div>
      {error ? <p className="mt-2 text-xs text-alert">{error}</p> : null}
      {items.length ? (
        <ul className="mt-3 space-y-1.5">
          {items.map((a) => (
            <li key={a.id} className="flex items-center gap-2 rounded-[6px] border border-line px-2.5 py-2">
              <span className="text-text-muted">{iconFor(a.content_type)}</span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm text-text">{a.filename}</span>
                <span className="text-xs text-text-muted">
                  {formatBytes(a.size_bytes)} · {formatDate(a.created_at)}
                </span>
              </span>
              <button
                type="button"
                onClick={() => void onDownload(a)}
                className="inline-flex h-7 w-7 items-center justify-center rounded-full text-text-muted hover:bg-bg-muted hover:text-text"
                aria-label={`Download ${a.filename}`}
              >
                <Download className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  if (window.confirm(`Delete ${a.filename}?`)) void onDelete(a);
                }}
                className="inline-flex h-7 w-7 items-center justify-center rounded-full text-text-muted hover:bg-alert-soft hover:text-alert"
                aria-label={`Delete ${a.filename}`}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </AssociationCard>
  );
}
