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
import { ACTION_CATALOG } from "./flowModel";

type Props = {
  open: boolean;
  onClose: () => void;
  onPick: (actionType: string) => void;
  initialQuery?: string;
};

export function ActionPicker({ open, onClose, onPick, initialQuery }: Props) {
  const [q, setQ] = useState(initialQuery ?? "");

  useEffect(() => {
    if (open) setQ(initialQuery ?? "");
  }, [open, initialQuery]);

  const items = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return ACTION_CATALOG;
    return ACTION_CATALOG.filter(
      (a) =>
        a.label.toLowerCase().includes(needle) ||
        a.type.toLowerCase().includes(needle),
    );
  }, [q]);

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle>Add an action</DialogTitle>
          <DialogDescription>
            Choose what happens next in this flow
          </DialogDescription>
        </DialogHeader>
        <div className="shrink-0 border-b border-slate-100 px-5 py-3">
          <div className="flex h-9 items-center gap-2 rounded-[8px] border border-slate-200 bg-slate-50 px-2.5">
            <Search className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <input
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search actions"
              className="h-full w-full bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400"
            />
          </div>
        </div>
        <DialogBody>
          <ul className="py-1">
            {items.map((a) => (
              <li key={a.type}>
                <button
                  type="button"
                  onClick={() => {
                    onPick(a.type);
                    onClose();
                    setQ("");
                  }}
                  className="flex w-full flex-col gap-0.5 px-5 py-2.5 text-left transition hover:bg-slate-50"
                >
                  <span className="text-sm font-semibold text-slate-900">
                    {a.label}
                  </span>
                  <span className="text-[11px] text-slate-400">{a.type}</span>
                </button>
              </li>
            ))}
            {!items.length ? (
              <li className="px-5 py-10 text-center text-sm text-slate-400">
                No actions match
              </li>
            ) : null}
          </ul>
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}
