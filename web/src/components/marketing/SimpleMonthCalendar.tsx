"use client";

import { useMemo, useState } from "react";

export type CalEvent = { id: string; title: string; start: string };

type Props = {
  events: CalEvent[];
};

export function SimpleMonthCalendar({ events }: Props) {
  const [cursor, setCursor] = useState(() => {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), 1);
  });

  const days = useMemo(() => {
    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    const firstDow = new Date(year, month, 1).getDay();
    const dim = new Date(year, month + 1, 0).getDate();
    const cells: Array<{ date: Date | null }> = [];
    for (let i = 0; i < firstDow; i++) cells.push({ date: null });
    for (let d = 1; d <= dim; d++) cells.push({ date: new Date(year, month, d) });
    return cells;
  }, [cursor]);

  function dayKey(d: Date) {
    return d.toISOString().slice(0, 10);
  }

  const byDay = useMemo(() => {
    const map = new Map<string, CalEvent[]>();
    for (const e of events) {
      const key = e.start.slice(0, 10);
      const list = map.get(key) || [];
      list.push(e);
      map.set(key, list);
    }
    return map;
  }, [events]);

  const label = cursor.toLocaleString(undefined, { month: "long", year: "numeric" });

  return (
    <div className="rounded-[10px] border border-line bg-white p-3">
      <div className="mb-3 flex items-center justify-between gap-2">
        <button
          type="button"
          className="rounded-[6px] border border-line px-2 py-1 text-sm"
          onClick={() =>
            setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))
          }
        >
          Prev
        </button>
        <h3 className="text-sm font-semibold">{label}</h3>
        <div className="flex gap-2">
          <button
            type="button"
            className="rounded-[6px] border border-line px-2 py-1 text-sm"
            onClick={() => {
              const n = new Date();
              setCursor(new Date(n.getFullYear(), n.getMonth(), 1));
            }}
          >
            Today
          </button>
          <button
            type="button"
            className="rounded-[6px] border border-line px-2 py-1 text-sm"
            onClick={() =>
              setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))
            }
          >
            Next
          </button>
        </div>
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-medium text-text-soft">
        {["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"].map((d) => (
          <div key={d} className="py-1">
            {d}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {days.map((cell, idx) => {
          const key = cell.date ? dayKey(cell.date) : `e-${idx}`;
          const items = cell.date ? byDay.get(key) || [] : [];
          const isToday =
            cell.date && dayKey(cell.date) === new Date().toISOString().slice(0, 10);
          return (
            <div
              key={key}
              className={`min-h-[72px] rounded-[6px] border border-line/70 p-1 text-left ${
                cell.date ? "bg-white" : "bg-bg-muted/30"
              }`}
            >
              {cell.date ? (
                <>
                  <span
                    className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] ${
                      isToday ? "bg-info text-white" : "text-text-muted"
                    }`}
                  >
                    {cell.date.getDate()}
                  </span>
                  <ul className="mt-1 space-y-0.5">
                    {items.slice(0, 3).map((e) => (
                      <li
                        key={e.id}
                        className="truncate rounded-[3px] bg-bg-muted px-1 text-[10px] text-text"
                        title={e.title}
                      >
                        {e.title}
                      </li>
                    ))}
                  </ul>
                </>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
