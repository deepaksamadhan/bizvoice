"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ApiError } from "@/lib/api/client";
import {
  getCampaign,
  updateCampaignBrief,
  type CampaignItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function CampaignBriefPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { ready, tenantId } = useAuth();
  const [campaign, setCampaign] = useState<CampaignItem | null>(null);
  const [goal, setGoal] = useState("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState("");
  const [notes, setNotes] = useState("");
  const [startAt, setStartAt] = useState("");
  const [endAt, setEndAt] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const c = await getCampaign(id);
      setCampaign(c);
      setGoal(c.goal || "");
      setNotes(c.notes || "");
      setAudience(String((c.audience_json as { summary?: string } | null)?.summary || ""));
      setTone(String((c.messaging_json as { tone?: string } | null)?.tone || ""));
      setStartAt(c.start_at ? c.start_at.slice(0, 10) : "");
      setEndAt(c.end_at ? c.end_at.slice(0, 10) : "");
    } catch (err) {
      setError(errMessage(err, "Failed to load brief"));
    }
  }, [id]);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function save() {
    if (!id) return;
    try {
      await updateCampaignBrief(id, {
        goal,
        notes,
        audience_json: { summary: audience },
        messaging_json: { tone },
        start_at: startAt ? new Date(startAt).toISOString() : undefined,
        end_at: endAt ? new Date(endAt).toISOString() : undefined,
      });
      router.push(`/app/marketing/campaigns/${id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Could not save brief"));
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-4 p-5">
      <Link
        href={`/app/marketing/campaigns/${id}?view=canvas`}
        className="text-sm text-info"
      >
        ← Back to canvas
      </Link>
      <h1 className="text-lg font-semibold">
        Campaign brief — {campaign?.name || "…"}
      </h1>
      {error ? (
        <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {error}
        </p>
      ) : null}
      <p className="text-sm text-text-muted">
        Context files upload is scaffolded — paste brief notes below for now.
      </p>
      <label className="block text-sm font-medium">
        Goal
        <textarea
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          rows={3}
          className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
        />
      </label>
      <label className="block text-sm font-medium">
        Audience
        <textarea
          value={audience}
          onChange={(e) => setAudience(e.target.value)}
          rows={2}
          className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
        />
      </label>
      <label className="block text-sm font-medium">
        Messaging / tone
        <input
          value={tone}
          onChange={(e) => setTone(e.target.value)}
          className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
        />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium">
          Start
          <input
            type="date"
            value={startAt}
            onChange={(e) => setStartAt(e.target.value)}
            className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
          />
        </label>
        <label className="block text-sm font-medium">
          End
          <input
            type="date"
            value={endAt}
            onChange={(e) => setEndAt(e.target.value)}
            className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
          />
        </label>
      </div>
      <label className="block text-sm font-medium">
        Notes
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          rows={4}
          className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
        />
      </label>
      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={() => void save()}
          className="h-9 rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
        >
          Save changes
        </button>
      </div>
    </div>
  );
}
