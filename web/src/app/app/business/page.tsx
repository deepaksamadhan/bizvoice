"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ApiError } from "@/lib/api/client";
import {
  getBusinessProfile,
  saveBusinessProfile,
  type BusinessProfile,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function BusinessPage() {
  const { ready, tenantId } = useAuth();
  const [profile, setProfile] = useState<Partial<BusinessProfile>>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const body = await getBusinessProfile();
      setProfile(body);
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load profile"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onSave() {
    setBusy(true);
    setSaved(false);
    try {
      const body = await saveBusinessProfile({
        legal_name: profile.legal_name || null,
        display_name: profile.display_name || null,
        timezone: profile.timezone || null,
        address: profile.address || null,
        website: profile.website || null,
        support_email: profile.support_email || null,
        support_phone: profile.support_phone || null,
        hours_json: profile.hours_json || null,
      });
      setProfile(body);
      setSaved(true);
    } catch (err) {
      setError(errMessage(err, "Save failed"));
    } finally {
      setBusy(false);
    }
  }

  function field(
    key: keyof BusinessProfile,
    label: string,
    opts?: { multiline?: boolean },
  ) {
    const value = (profile[key] as string | null | undefined) ?? "";
    if (opts?.multiline) {
      return (
        <label className="block space-y-1 text-sm">
          <span className="font-medium text-text-muted">{label}</span>
          <textarea
            className="min-h-24 w-full rounded-xl border border-line px-3 py-2"
            value={value}
            onChange={(e) =>
              setProfile((p) => ({ ...p, [key]: e.target.value }))
            }
          />
        </label>
      );
    }
    return (
      <label className="block space-y-1 text-sm">
        <span className="font-medium text-text-muted">{label}</span>
        <input
          className="w-full rounded-xl border border-line px-3 py-2"
          value={value}
          onChange={(e) =>
            setProfile((p) => ({ ...p, [key]: e.target.value }))
          }
        />
      </label>
    );
  }

  return (
    <div>
      <PageHeader
        title="Business"
        description="Company profile used by agents for hours, contact, and branding."
        actions={
          <button
            type="button"
            disabled={busy}
            onClick={() => void onSave()}
            className="rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
          >
            Save profile
          </button>
        }
      />
      {error ? (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}
      {saved ? (
        <p className="mb-4 text-sm text-emerald-700">Profile saved.</p>
      ) : null}

      <div className="card grid gap-4 p-6 md:grid-cols-2">
        {field("display_name", "Display name")}
        {field("legal_name", "Legal name")}
        {field("timezone", "Timezone")}
        {field("website", "Website")}
        {field("support_email", "Support email")}
        {field("support_phone", "Support phone")}
        <div className="md:col-span-2">{field("address", "Address", { multiline: true })}</div>
      </div>
    </div>
  );
}
