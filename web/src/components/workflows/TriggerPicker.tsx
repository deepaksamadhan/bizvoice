"use client";

import { Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/Dialog";
import { TRIGGER_CATALOG } from "./flowModel";

type Props = {
  open: boolean;
  onClose: () => void;
  onPick: (triggerType: string) => void;
  current?: string;
};

export function TriggerPicker({ open, onClose, onPick, current }: Props) {
  const [q, setQ] = useState("");

  useEffect(() => {
    if (open) setQ("");
  }, [open]);

  const items = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return TRIGGER_CATALOG;
    return TRIGGER_CATALOG.filter(
      (t) =>
        t.label.toLowerCase().includes(needle) ||
        t.type.toLowerCase().includes(needle) ||
        t.blurb.toLowerCase().includes(needle),
    );
  }, [q]);

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Choose a trigger</DialogTitle>
          <DialogDescription>
            Enrollment starts when this event happens
          </DialogDescription>
        </DialogHeader>
        <div className="shrink-0 border-b border-slate-100 px-5 py-3">
          <div className="flex h-9 items-center gap-2 rounded-[8px] border border-slate-200 bg-slate-50 px-2.5">
            <Search className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <input
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search triggers"
              className="h-full w-full bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400"
            />
          </div>
        </div>
        <DialogBody>
          <ul className="py-1">
            {items.map((t) => {
              const active = current === t.type;
              return (
                <li key={t.type}>
                  <button
                    type="button"
                    onClick={() => {
                      onPick(t.type);
                      onClose();
                    }}
                    className={`flex w-full flex-col gap-0.5 px-5 py-3 text-left transition hover:bg-slate-50 ${
                      active ? "bg-emerald-50" : ""
                    }`}
                  >
                    <span className="text-sm font-semibold text-slate-900">
                      {t.label}
                    </span>
                    <span className="text-xs text-slate-500">{t.blurb}</span>
                  </button>
                </li>
              );
            })}
            {!items.length ? (
              <li className="px-5 py-10 text-center text-sm text-slate-400">
                No triggers match
              </li>
            ) : null}
          </ul>
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}
