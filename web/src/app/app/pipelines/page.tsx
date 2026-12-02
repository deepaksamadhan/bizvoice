"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { Button } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  createPipeline,
  createPipelineStage,
  listPipelines,
  updatePipelineStage,
  type PipelineItem,
  type PipelineStage,
} from "@/lib/api/sales";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

const fieldClass =
  "h-9 rounded-[6px] border border-line bg-white px-3 text-sm outline-none focus:border-line-strong";

export default function PipelinesPage() {
  const { ready, tenantId } = useAuth();
  const [items, setItems] = useState<PipelineItem[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<{
    pipelineId: string;
    stage: PipelineStage;
  } | null>(null);
  const [editName, setEditName] = useState("");
  const [editProbability, setEditProbability] = useState("50");
  const [editWon, setEditWon] = useState(false);
  const [editLost, setEditLost] = useState(false);
  const [newStageName, setNewStageName] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const body = await listPipelines();
      setItems(body.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load pipelines"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  async function onCreate() {
    if (!name.trim()) return;
    setBusy(true);
    try {
      await createPipeline({ name: name.trim() });
      setName("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Create failed"));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(pipelineId: string, stage: PipelineStage) {
    setEditing({ pipelineId, stage });
    setEditName(stage.name);
    setEditProbability(String(stage.probability ?? 50));
    setEditWon(Boolean(stage.is_closed_won));
    setEditLost(Boolean(stage.is_closed_lost));
  }

  async function saveEdit() {
    if (!editing || !editName.trim()) return;
    setBusy(true);
    try {
      const pct = Math.min(
        100,
        Math.max(0, Number(editProbability) || 0),
      );
      await updatePipelineStage(editing.pipelineId, editing.stage.id, {
        name: editName.trim(),
        probability: pct,
        is_closed_won: editWon,
        is_closed_lost: editLost && !editWon,
      });
      setEditing(null);
      await load();
    } catch (err) {
      setError(errMessage(err, "Stage update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function addStage(pipelineId: string) {
    const label = (newStageName[pipelineId] || "").trim();
    if (!label) return;
    setBusy(true);
    try {
      await createPipelineStage(pipelineId, {
        name: label,
        probability: 50,
      });
      setNewStageName((prev) => ({ ...prev, [pipelineId]: "" }));
      await load();
    } catch (err) {
      setError(errMessage(err, "Add stage failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pipelines"
        description="Configure sales pipelines, stage probabilities, and won/lost outcomes."
      />
      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-3 rounded-[8px] border border-line bg-white p-5">
        <input
          className={`${fieldClass} min-w-[220px] flex-1`}
          placeholder="New pipeline name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Button
          disabled={busy || !name.trim()}
          onClick={() => void onCreate()}
        >
          Create pipeline
        </Button>
      </div>

      <div className="space-y-4">
        {items.map((p) => (
          <section
            key={p.id}
            className="rounded-[8px] border border-line bg-white p-5"
          >
            <div className="mb-4 flex items-center gap-2">
              <h2 className="text-base font-bold text-text">{p.name}</h2>
              {p.is_default ? (
                <StatusPill tone="success">default</StatusPill>
              ) : null}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr className="text-xs text-text-muted">
                    <th className="pb-2 font-medium">Stage</th>
                    <th className="pb-2 font-medium">Probability</th>
                    <th className="pb-2 font-medium">Outcome</th>
                    <th className="pb-2" />
                  </tr>
                </thead>
                <tbody>
                  {[...p.stages]
                    .sort((a, b) => a.position - b.position)
                    .map((s) => {
                      const isEditing =
                        editing?.pipelineId === p.id &&
                        editing.stage.id === s.id;
                      return (
                        <tr key={s.id} className="border-t border-line">
                          <td className="py-2 pr-3">
                            {isEditing ? (
                              <input
                                className={fieldClass}
                                value={editName}
                                onChange={(e) => setEditName(e.target.value)}
                              />
                            ) : (
                              <span className="font-medium">{s.name}</span>
                            )}
                          </td>
                          <td className="py-2 pr-3">
                            {isEditing ? (
                              <input
                                className={`${fieldClass} w-20`}
                                inputMode="numeric"
                                value={editProbability}
                                onChange={(e) =>
                                  setEditProbability(e.target.value)
                                }
                              />
                            ) : (
                              <span className="text-text-muted">
                                {s.probability ?? 0}%
                              </span>
                            )}
                          </td>
                          <td className="py-2 pr-3">
                            {isEditing ? (
                              <div className="flex gap-3 text-xs">
                                <label className="flex items-center gap-1">
                                  <input
                                    type="checkbox"
                                    checked={editWon}
                                    onChange={(e) => {
                                      setEditWon(e.target.checked);
                                      if (e.target.checked) {
                                        setEditLost(false);
                                        setEditProbability("100");
                                      }
                                    }}
                                  />
                                  Won
                                </label>
                                <label className="flex items-center gap-1">
                                  <input
                                    type="checkbox"
                                    checked={editLost}
                                    onChange={(e) => {
                                      setEditLost(e.target.checked);
                                      if (e.target.checked) {
                                        setEditWon(false);
                                        setEditProbability("0");
                                      }
                                    }}
                                  />
                                  Lost
                                </label>
                              </div>
                            ) : s.is_closed_won ? (
                              <span className="text-emerald-700">Won</span>
                            ) : s.is_closed_lost ? (
                              <span className="text-rose-700">Lost</span>
                            ) : (
                              <span className="text-text-soft">Open</span>
                            )}
                          </td>
                          <td className="py-2 text-right">
                            {isEditing ? (
                              <div className="flex justify-end gap-2">
                                <Button
                                  className="h-8 text-xs"
                                  disabled={busy}
                                  onClick={() => void saveEdit()}
                                >
                                  Save
                                </Button>
                                <Button
                                  variant="ghost"
                                  className="h-8 text-xs"
                                  onClick={() => setEditing(null)}
                                >
                                  Cancel
                                </Button>
                              </div>
                            ) : (
                              <Button
                                variant="secondary"
                                className="h-8 text-xs"
                                onClick={() => startEdit(p.id, s)}
                              >
                                Edit
                              </Button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <input
                className={`${fieldClass} min-w-[180px] flex-1`}
                placeholder="New stage name"
                value={newStageName[p.id] || ""}
                onChange={(e) =>
                  setNewStageName((prev) => ({
                    ...prev,
                    [p.id]: e.target.value,
                  }))
                }
              />
              <Button
                variant="secondary"
                disabled={busy || !(newStageName[p.id] || "").trim()}
                onClick={() => void addStage(p.id)}
              >
                Add stage
              </Button>
            </div>
          </section>
        ))}
        {!items.length ? (
          <p className="text-sm text-text-muted">No pipelines yet.</p>
        ) : null}
      </div>
    </div>
  );
}
