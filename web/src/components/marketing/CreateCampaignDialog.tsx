"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronRight,
  FileUp,
  Copy,
  LayoutTemplate,
  Sparkles,
  SquareDashed,
  X,
} from "lucide-react";
import {
  cloneMarketingCampaign,
  createCampaign,
  generateMarketingCampaign,
  listCampaigns,
} from "@/lib/api/platform";
import { ApiError } from "@/lib/api/client";

type Path =
  | "menu"
  | "ai"
  | "scratch"
  | "upload"
  | "clone"
  | "template";

type Props = {
  open: boolean;
  onClose: () => void;
};

function errMessage(err: unknown, fallback: string) {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const PATHS: Array<{
  id: Path;
  title: string;
  description: string;
  icon: React.ReactNode;
}> = [
  {
    id: "ai",
    title: "Start with AI",
    description: "Describe your goals and AI builds a plan, assets, and automations",
    icon: <Sparkles className="h-5 w-5 text-orange" />,
  },
  {
    id: "scratch",
    title: "Start from scratch",
    description: "Open a blank canvas",
    icon: <SquareDashed className="h-5 w-5 text-info" />,
  },
  {
    id: "upload",
    title: "Upload documents",
    description: "Use a brief, strategy doc, or deck to set up your campaign",
    icon: <FileUp className="h-5 w-5 text-text-muted" />,
  },
  {
    id: "clone",
    title: "Clone campaign",
    description: "Copy an existing campaign and select which elements to carry over",
    icon: <Copy className="h-5 w-5 text-text-muted" />,
  },
  {
    id: "template",
    title: "Use a template",
    description: "Pick a proven campaign framework",
    icon: <LayoutTemplate className="h-5 w-5 text-text-muted" />,
  },
];

export function CreateCampaignDialog({ open, onClose }: Props) {
  const router = useRouter();
  const [path, setPath] = useState<Path>("menu");
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cloneSource, setCloneSource] = useState("");
  const [sources, setSources] = useState<Array<{ id: string; name: string }>>([]);

  if (!open) return null;

  async function loadSources() {
    try {
      const res = await listCampaigns();
      setSources((res.items ?? []).map((c) => ({ id: c.id, name: c.name })));
    } catch {
      setSources([]);
    }
  }

  async function goScratch() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const c = await createCampaign({
        name: name.trim(),
        channel: "whatsapp",
        status: "draft",
        notes: notes.trim() || undefined,
        create_path: "scratch",
        canvas_json: { nodes: [], edges: [] },
      });
      onClose();
      router.push(`/app/marketing/campaigns/${c.id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Could not create campaign"));
    } finally {
      setBusy(false);
    }
  }

  async function goAi() {
    if (!prompt.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await generateMarketingCampaign({
        prompt: prompt.trim(),
        name: name.trim() || undefined,
      });
      onClose();
      router.push(`/app/marketing/campaigns/${res.campaign.id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Could not generate campaign"));
    } finally {
      setBusy(false);
    }
  }

  async function goUpload() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const c = await createCampaign({
        name: name.trim(),
        channel: "whatsapp",
        status: "draft",
        notes: notes.trim() || "Uploaded brief — extract assets next.",
        create_path: "upload",
        goal: notes.trim() || undefined,
        canvas_json: { nodes: [], edges: [] },
      });
      onClose();
      router.push(`/app/marketing/campaigns/${c.id}/brief`);
    } catch (err) {
      setError(errMessage(err, "Could not create campaign from documents"));
    } finally {
      setBusy(false);
    }
  }

  async function goClone() {
    if (!cloneSource) return;
    setBusy(true);
    setError(null);
    try {
      const c = await cloneMarketingCampaign(cloneSource, {
        name: name.trim() || undefined,
        clone_assets: true,
      });
      onClose();
      router.push(`/app/marketing/campaigns/${c.id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Could not clone campaign"));
    } finally {
      setBusy(false);
    }
  }

  async function goTemplate() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const emailId = crypto.randomUUID();
      const waId = crypto.randomUUID();
      const c = await createCampaign({
        name: name.trim(),
        channel: "whatsapp",
        status: "draft",
        create_path: "template",
        goal: "Nurture leads with email + WhatsApp follow-up",
        canvas_json: {
          nodes: [
            {
              id: emailId,
              type: "asset",
              position: { x: 80, y: 100 },
              data: { asset_type: "email", label: "Welcome email", status: "draft" },
            },
            {
              id: waId,
              type: "asset",
              position: { x: 340, y: 100 },
              data: {
                asset_type: "whatsapp",
                label: "WhatsApp nudge",
                status: "draft",
              },
            },
          ],
          edges: [{ id: crypto.randomUUID(), source: emailId, target: waId }],
        },
      });
      onClose();
      router.push(`/app/marketing/campaigns/${c.id}?view=canvas`);
    } catch (err) {
      setError(errMessage(err, "Could not create from template"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-[12px] border border-line bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-base font-semibold text-text">
            {path === "menu"
              ? "Create a campaign"
              : PATHS.find((p) => p.id === path)?.title}
          </h2>
          <button
            type="button"
            aria-label="Close the dialog"
            onClick={onClose}
            className="rounded-[6px] p-1 text-text-muted hover:bg-bg-muted"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 p-5">
          {error ? (
            <p className="rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
              {error}
            </p>
          ) : null}

          {path === "menu" ? (
            <div className="space-y-2">
              {PATHS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setPath(p.id);
                    setError(null);
                    if (p.id === "clone") void loadSources();
                  }}
                  className="flex w-full items-center gap-3 rounded-[10px] border border-line px-4 py-3 text-left hover:bg-bg-muted"
                >
                  <span className="flex h-10 w-10 items-center justify-center rounded-full bg-bg-muted">
                    {p.icon}
                  </span>
                  <span className="flex-1">
                    <span className="block text-sm font-semibold text-text">
                      {p.title}
                    </span>
                    <span className="block text-xs text-text-muted">
                      {p.description}
                    </span>
                  </span>
                  <ChevronRight className="h-4 w-4 text-text-soft" />
                </button>
              ))}
            </div>
          ) : null}

          {path === "scratch" || path === "upload" || path === "template" ? (
            <div className="space-y-3">
              <label className="block text-sm font-medium text-text">
                Campaign name *
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                  placeholder="Campaign name"
                />
              </label>
              <label className="block text-sm font-medium text-text">
                {path === "upload" ? "Notes / brief excerpt" : "Campaign notes"}
                <textarea
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  rows={3}
                  className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
                  placeholder={
                    path === "upload"
                      ? "Paste key points from your brief or strategy doc"
                      : "Optional notes"
                  }
                />
              </label>
            </div>
          ) : null}

          {path === "ai" ? (
            <div className="space-y-3">
              <label className="block text-sm font-medium text-text">
                Campaign name
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                  placeholder="Optional name"
                />
              </label>
              <label className="block text-sm font-medium text-text">
                Describe your goals *
                <textarea
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={4}
                  className="mt-1 w-full rounded-[6px] border border-line px-3 py-2 text-sm"
                  placeholder="e.g. Launch a WhatsApp + email nurture for trial signups..."
                />
              </label>
              <p className="text-xs text-text-soft">
                Creates a draft plan and assets. Never auto-publishes.
              </p>
            </div>
          ) : null}

          {path === "clone" ? (
            <div className="space-y-3">
              <label className="block text-sm font-medium text-text">
                Source campaign *
                <select
                  value={cloneSource}
                  onChange={(e) => setCloneSource(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                >
                  <option value="">Select campaign</option>
                  {sources.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-text">
                New name
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-line px-3 text-sm"
                  placeholder="Leave blank to append (copy)"
                />
              </label>
            </div>
          ) : null}
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-line px-5 py-4">
          <button
            type="button"
            onClick={path === "menu" ? onClose : () => setPath("menu")}
            className="text-sm text-text-muted hover:text-text"
          >
            {path === "menu" ? "Cancel" : "Back"}
          </button>
          {path !== "menu" ? (
            <button
              type="button"
              disabled={
                busy ||
                (path === "ai" && !prompt.trim()) ||
                ((path === "scratch" || path === "upload" || path === "template") &&
                  !name.trim()) ||
                (path === "clone" && !cloneSource)
              }
              onClick={() => {
                if (path === "scratch") void goScratch();
                if (path === "ai") void goAi();
                if (path === "upload") void goUpload();
                if (path === "clone") void goClone();
                if (path === "template") void goTemplate();
              }}
              className="inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white disabled:opacity-50"
            >
              {busy ? "Working…" : "Create campaign"}
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
