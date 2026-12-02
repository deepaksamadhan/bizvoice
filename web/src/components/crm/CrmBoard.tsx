"use client";

import { useState, type DragEvent, type ReactNode } from "react";
import { GripVertical } from "lucide-react";

export type CrmBoardColumn<T> = {
  id: string;
  label: string;
  tone?: string;
  items: T[];
};

type Props<T> = {
  columns: CrmBoardColumn<T>[];
  renderCard: (item: T) => ReactNode;
  getKey: (item: T) => string;
  emptyLabel?: string;
  /** HubSpot-style column footer (e.g. + Task). */
  renderColumnFooter?: (col: CrmBoardColumn<T>) => ReactNode;
  /**
   * Enable drag-and-drop between columns. Called when a card is dropped
   * onto a different column. Parent should persist the move (PATCH).
   */
  onMove?: (itemKey: string, toColumnId: string, fromColumnId: string) => void;
  /** Disable dragging while a move is in flight. */
  moveDisabled?: boolean;
};

const TONE: Record<string, string> = {
  blue: "bg-[#D0E8F5] text-info",
  orange: "bg-orange-soft text-orange",
  green: "bg-green-soft text-green",
  pink: "bg-pink-soft text-pink",
  violet: "bg-violet-soft text-violet",
  slate: "bg-bg-muted text-text-muted",
  muted: "bg-bg-muted text-text-muted",
};

type DragPayload = { key: string; fromColumnId: string };

export function CrmBoard<T>({
  columns,
  renderCard,
  getKey,
  emptyLabel = "No records",
  renderColumnFooter,
  onMove,
  moveDisabled = false,
}: Props<T>) {
  const [dragging, setDragging] = useState<DragPayload | null>(null);
  const [overColumnId, setOverColumnId] = useState<string | null>(null);
  const canDrag = Boolean(onMove) && !moveDisabled;

  function onDragStart(e: DragEvent, key: string, fromColumnId: string) {
    if (!canDrag) return;
    const payload: DragPayload = { key, fromColumnId };
    setDragging(payload);
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("application/x-crm-board", JSON.stringify(payload));
    e.dataTransfer.setData("text/plain", key);
  }

  function onDragEnd() {
    setDragging(null);
    setOverColumnId(null);
  }

  function onDragOverColumn(e: DragEvent, columnId: string) {
    if (!canDrag || !dragging) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    if (overColumnId !== columnId) setOverColumnId(columnId);
  }

  function onDragLeaveColumn(e: DragEvent, columnId: string) {
    const related = e.relatedTarget as Node | null;
    if (related && (e.currentTarget as HTMLElement).contains(related)) return;
    if (overColumnId === columnId) setOverColumnId(null);
  }

  function onDropColumn(e: DragEvent, toColumnId: string) {
    e.preventDefault();
    if (!canDrag || !onMove) return;
    let payload = dragging;
    try {
      const raw = e.dataTransfer.getData("application/x-crm-board");
      if (raw) payload = JSON.parse(raw) as DragPayload;
    } catch {
      /* use state */
    }
    setOverColumnId(null);
    setDragging(null);
    if (!payload?.key || payload.fromColumnId === toColumnId) return;
    onMove(payload.key, toColumnId, payload.fromColumnId);
  }

  return (
    <div className="flex gap-3 overflow-x-auto pb-4">
      {columns.map((col) => {
        const isOver = overColumnId === col.id && dragging?.fromColumnId !== col.id;
        return (
          <section
            key={col.id}
            className={`flex w-[280px] shrink-0 flex-col border bg-bg-muted transition ${
              isOver ? "border-primary ring-2 ring-primary/20" : "border-line"
            }`}
            style={{ borderRadius: "var(--radius-md)" }}
            onDragOver={(e) => onDragOverColumn(e, col.id)}
            onDragLeave={(e) => onDragLeaveColumn(e, col.id)}
            onDrop={(e) => onDropColumn(e, col.id)}
          >
            <header className="flex items-center justify-between gap-2 px-3 py-3">
              <div className="flex items-center gap-2">
                <span
                  className={`rounded-[6px] px-2.5 py-0.5 text-xs font-normal ${
                    TONE[col.tone || "muted"] || TONE.muted
                  }`}
                >
                  {col.label}
                </span>
                <span className="text-xs text-text-soft">{col.items.length}</span>
              </div>
            </header>
            <div className="flex min-h-[120px] flex-1 flex-col gap-2 px-2 pb-2">
              {col.items.map((item) => {
                const key = getKey(item);
                const isDragging = dragging?.key === key;
                return (
                  <div
                    key={key}
                    draggable={canDrag}
                    onDragStart={(e) => onDragStart(e, key, col.id)}
                    onDragEnd={onDragEnd}
                    className={`border border-line bg-white p-3 shadow-[var(--shadow)] transition ${
                      canDrag ? "cursor-grab active:cursor-grabbing" : ""
                    } ${isDragging ? "opacity-40" : ""}`}
                    style={{ borderRadius: "var(--radius-sm)" }}
                  >
                    <div className="flex gap-1.5">
                      {canDrag ? (
                        <span
                          className="mt-0.5 shrink-0 text-text-soft"
                          aria-hidden
                          title="Drag to another column"
                        >
                          <GripVertical className="h-4 w-4" />
                        </span>
                      ) : null}
                      <div className="min-w-0 flex-1">{renderCard(item)}</div>
                    </div>
                  </div>
                );
              })}
              {!col.items.length ? (
                <p
                  className={`px-2 py-6 text-center text-xs ${
                    isOver ? "text-primary" : "text-text-soft"
                  }`}
                >
                  {isOver ? "Drop here" : emptyLabel}
                </p>
              ) : isOver ? (
                <p className="rounded-[6px] border border-dashed border-primary/40 bg-primary/5 px-2 py-3 text-center text-xs text-primary">
                  Drop here
                </p>
              ) : null}
            </div>
            {renderColumnFooter ? (
              <div className="border-t border-line px-2 py-2">
                {renderColumnFooter(col)}
              </div>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}
