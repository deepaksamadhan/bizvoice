"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronDown,
  Handshake,
  LogOut,
  Plus,
  Search,
  Settings,
  UserPlus,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth/AuthProvider";
import { Button } from "@/components/ui";
import { SETTINGS_NAV } from "@/lib/nav";

export function TopBar() {
  const { user, tenants, tenantId, selectTenant, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const settingsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open && !settingsOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (menuRef.current?.contains(e.target as Node)) return;
      if (settingsRef.current?.contains(e.target as Node)) return;
      setOpen(false);
      setSettingsOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open, settingsOpen]);

  function go(path: string) {
    setOpen(false);
    setSettingsOpen(false);
    router.push(path);
  }

  return (
    <header className="sticky top-0 z-20 flex h-12 shrink-0 items-center justify-between gap-4 bg-bg-sidebar px-4">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <div className="relative hidden max-w-md flex-1 md:block">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-white/45" />
          <input
            className="h-8 w-full rounded-full border-0 bg-white/10 pr-3 pl-9 text-sm text-white outline-none placeholder:text-white/45 focus:bg-white/15"
            placeholder="Find in BizVoice"
            aria-label="Find in BizVoice"
          />
        </div>

        <select
          className="h-8 max-w-[200px] truncate rounded-full border border-white/20 bg-transparent px-3 text-xs text-white outline-none"
          value={tenantId ?? ""}
          onChange={(e) => selectTenant(e.target.value)}
          disabled={!tenants.length}
          aria-label="Tenant"
        >
          {tenants.length === 0 ? (
            <option value="">No tenants</option>
          ) : (
            tenants.map((t) => (
              <option key={t.id} value={t.id} className="text-text">
                {t.name} ({t.role})
              </option>
            ))
          )}
        </select>
      </div>

      <div className="flex items-center gap-2">
        <span className="hidden items-center gap-2 text-xs text-white/70 sm:inline-flex">
          <span className="live-dot h-1.5 w-1.5 rounded-full bg-green" />
          {user?.email ?? "Signed in"}
        </span>

        <div className="relative" ref={menuRef}>
          <Button
            variant="primary"
            className="h-8 gap-1 px-3"
            onClick={() => {
              setSettingsOpen(false);
              setOpen((v) => !v);
            }}
          >
            <Plus className="h-4 w-4" />
            New
            <ChevronDown className="h-3.5 w-3.5 opacity-80" />
          </Button>
          {open ? (
            <div
              className="absolute right-0 mt-2 w-52 overflow-hidden border border-line bg-white py-1 shadow-[var(--shadow-lg)]"
              style={{ borderRadius: "var(--radius-md)" }}
            >
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-text hover:bg-bg-muted"
                onClick={() => go("/app/contacts?create=1")}
              >
                <Users className="h-4 w-4 text-text-muted" />
                Contact
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-text hover:bg-bg-muted"
                onClick={() => go("/app/leads?create=1")}
              >
                <UserPlus className="h-4 w-4 text-text-muted" />
                Lead
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-text hover:bg-bg-muted"
                onClick={() => go("/app/deals")}
              >
                <Handshake className="h-4 w-4 text-text-muted" />
                Deal
              </button>
            </div>
          ) : null}
        </div>

        <div className="relative" ref={settingsRef}>
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              setSettingsOpen((v) => !v);
            }}
            className="inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-xs text-white/70 transition hover:bg-white/10 hover:text-white"
            aria-label="Settings"
            aria-expanded={settingsOpen}
          >
            <Settings className="h-4 w-4" />
            <span className="hidden sm:inline">Settings</span>
          </button>
          {settingsOpen ? (
            <div
              className="absolute right-0 mt-2 w-56 overflow-hidden border border-line bg-white py-1 shadow-[var(--shadow-lg)]"
              style={{ borderRadius: "var(--radius-md)" }}
            >
              {SETTINGS_NAV.children.map((item) => (
                <button
                  key={item.href}
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-text hover:bg-bg-muted"
                  onClick={() => go(item.href)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          ) : null}
        </div>

        <button
          type="button"
          onClick={() => logout()}
          className="inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-xs text-white/70 transition hover:bg-white/10 hover:text-white"
          aria-label="Sign out"
        >
          <LogOut className="h-4 w-4" />
          <span className="hidden sm:inline">Sign out</span>
        </button>
      </div>
    </header>
  );
}
