"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createVoiceNumber,
  listVoiceNumbers,
  updateVoiceNumber,
  type VoiceNumberItem,
} from "@/lib/api/voice";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function NumbersPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<VoiceNumberItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [e164, setE164] = useState("");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setError(null);
    try {
      const body = await listVoiceNumbers(id);
      setItems(body.items ?? []);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load voice numbers"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load(tenantId);
  }, [ready, tenantId, load]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    if (!tenantId || !e164.trim()) return;
    setSaving(true);
    setMsg(null);
    setError(null);
    try {
      await createVoiceNumber(tenantId, { e164: e164.trim() });
      setE164("");
      setMsg("Number added");
      await load(tenantId);
    } catch (err) {
      setError(errMessage(err, "Could not add number"));
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(row: VoiceNumberItem) {
    if (!tenantId) return;
    try {
      await updateVoiceNumber(tenantId, row.id, { is_active: !row.is_active });
      await load(tenantId);
    } catch (err) {
      setError(errMessage(err, "Could not update number"));
    }
  }

  return (
    <div>
      <PageHeader
        title="Phone Numbers"
        description="Map DIDs to this tenant for inbound voice routing (voice_numbers)."
      />

      {error ? (
        <p className="mb-4 rounded-2xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {error}
        </p>
      ) : null}
      {msg ? (
        <p className="mb-4 rounded-2xl bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-700">
          {msg}
        </p>
      ) : null}

      <form onSubmit={onCreate} className="card mb-4 flex flex-col gap-3 p-6 sm:flex-row sm:items-end">
        <label className="block flex-1 text-sm font-semibold">
          E.164 number
          <input
            value={e164}
            onChange={(ev) => setE164(ev.target.value)}
            placeholder="+9198XXXXXXXX"
            required
            className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 font-mono text-sm outline-none focus:border-sky-300"
          />
        </label>
        <button
          type="submit"
          disabled={saving || !e164.trim()}
          className="h-11 rounded-full bg-primary px-5 text-sm font-bold text-white disabled:opacity-60"
        >
          {saving ? "Adding…" : "Add number"}
        </button>
      </form>

      <div className="card overflow-hidden">
        {!ready || loading ? (
          <p className="p-6 text-sm text-text-muted">Loading…</p>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-text-muted">
            No voice numbers yet. Add your Vobiz DID so inbound calls resolve to this tenant.
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((row) => (
              <li
                key={row.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
              >
                <div>
                  <div className="font-mono text-sm font-bold">{row.e164}</div>
                  <div className="text-[11px] text-text-soft">
                    {row.provider} · {row.direction}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusPill tone={row.is_active ? "success" : "muted"}>
                    {row.is_active ? "Active" : "Inactive"}
                  </StatusPill>
                  <button
                    type="button"
                    onClick={() => void toggleActive(row)}
                    className="h-9 rounded-xl border border-line bg-white px-3 text-xs font-bold"
                  >
                    {row.is_active ? "Disable" : "Enable"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
