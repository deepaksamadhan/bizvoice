"use client";

import { useEffect, useState } from "react";
import { listHubAgents, type HubAgent } from "@/lib/api/agentHub";
import type { FlowNodeData } from "./flowModel";
import { ACTION_CATALOG, TRIGGER_CATALOG, labelForTrigger } from "./flowModel";

type Props = {
  data: FlowNodeData | null;
  triggerTypes: string[];
  onChange: (next: FlowNodeData) => void;
  onDelete?: () => void;
};

export function NodeConfigPanel({
  data,
  triggerTypes,
  onChange,
  onDelete,
}: Props) {
  const [hubAgents, setHubAgents] = useState<HubAgent[]>([]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const res = await listHubAgents();
        if (!cancelled) setHubAgents(res.items ?? []);
      } catch {
        if (!cancelled) setHubAgents([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!data) {
    return (
      <div className="flex h-full flex-col justify-center px-5 text-sm text-slate-500">
        Select a step on the canvas to configure it.
      </div>
    );
  }

  const params = data.params || {};
  const triggers =
    triggerTypes.length > 0
      ? triggerTypes
      : TRIGGER_CATALOG.map((t) => t.type);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-100 px-4 py-3">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          Step details
        </p>
        <p className="mt-1 text-sm font-semibold text-slate-900">{data.label}</p>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {data.kind === "trigger" ? (
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-slate-500">Trigger</span>
            <select
              className="h-9 w-full rounded-[6px] border border-slate-200 bg-white px-3 text-sm"
              value={data.triggerType || ""}
              onChange={(e) =>
                onChange({
                  ...data,
                  triggerType: e.target.value,
                  triggerConfigured: true,
                  subtitle: labelForTrigger(e.target.value),
                })
              }
            >
              {triggers.map((t) => (
                <option key={t} value={t}>
                  {labelForTrigger(t)}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="text-xs font-semibold text-emerald-600 hover:underline"
              onClick={() =>
                window.dispatchEvent(
                  new CustomEvent("bv-flow-choose-trigger", {
                    detail: { nodeId: "trigger" },
                  }),
                )
              }
            >
              Browse trigger catalog
            </button>
          </label>
        ) : null}

        {data.kind !== "trigger" ? (
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-slate-500">Action type</span>
            <select
              className="h-9 w-full rounded-[6px] border border-slate-200 bg-white px-3 text-sm"
              value={data.actionType || ""}
              onChange={(e) => {
                const cat = ACTION_CATALOG.find((a) => a.type === e.target.value);
                onChange({
                  ...data,
                  actionType: e.target.value,
                  kind: cat?.kind || data.kind,
                  label: cat?.label || e.target.value,
                  subtitle: e.target.value,
                  params: { ...(cat?.defaultParams || {}) },
                });
              }}
            >
              {ACTION_CATALOG.map((a) => (
                <option key={a.type} value={a.type}>
                  {a.label}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {data.actionType === "task.create" ||
        data.actionType === "crm.log_activity" ||
        data.actionType === "notification.create" ? (
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-slate-500">
              {data.actionType === "task.create"
                ? "Task title"
                : "Subject / message"}
            </span>
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              value={String(
                params.title || params.subject || params.message || "",
              )}
              onChange={(e) => {
                const key =
                  data.actionType === "task.create"
                    ? "title"
                    : data.actionType === "notification.create"
                      ? "message"
                      : "subject";
                onChange({
                  ...data,
                  params: { ...params, [key]: e.target.value },
                });
              }}
            />
          </label>
        ) : null}

        {data.actionType === "email.send" ? (
          <>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Subject</span>
              <input
                className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
                value={String(params.subject || "")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, subject: e.target.value },
                  })
                }
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Body</span>
              <textarea
                className="min-h-[100px] w-full rounded-[6px] border border-slate-200 px-3 py-2 text-sm"
                value={String(params.body || params.body_html || "")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: {
                      ...params,
                      body: e.target.value,
                      body_html: e.target.value,
                    },
                  })
                }
              />
            </label>
          </>
        ) : null}

        {data.actionType === "delay" ? (
          <div className="grid grid-cols-2 gap-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Amount</span>
              <input
                type="number"
                min={1}
                className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
                value={Number(params.amount || 1)}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, amount: Number(e.target.value || 1) },
                    subtitle: `${e.target.value || 1} ${params.unit || "days"}`,
                  })
                }
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Unit</span>
              <select
                className="h-9 w-full rounded-[6px] border border-slate-200 bg-white px-3 text-sm"
                value={String(params.unit || "days")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, unit: e.target.value },
                    subtitle: `${params.amount || 1} ${e.target.value}`,
                  })
                }
              >
                <option value="minutes">Minutes</option>
                <option value="hours">Hours</option>
                <option value="days">Days</option>
              </select>
            </label>
          </div>
        ) : null}

        {data.actionType === "branch.if_else" ? (
          <div className="space-y-2 rounded-[8px] border border-slate-200 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-500">If condition (AND)</p>
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              placeholder="Field (e.g. status)"
              value={String(
                (
                  (params.conditions as { rules?: { field?: string }[] })
                    ?.rules?.[0]?.field as string
                ) || "",
              )}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: {
                    ...params,
                    conditions: {
                      op: "and",
                      rules: [
                        {
                          field: e.target.value,
                          op:
                            (
                              params.conditions as {
                                rules?: { op?: string }[];
                              }
                            )?.rules?.[0]?.op || "eq",
                          value:
                            (
                              params.conditions as {
                                rules?: { value?: unknown }[];
                              }
                            )?.rules?.[0]?.value || "",
                        },
                      ],
                    },
                  },
                })
              }
            />
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              placeholder="Equals value"
              value={String(
                (
                  (params.conditions as { rules?: { value?: unknown }[] })
                    ?.rules?.[0]?.value as string
                ) || "",
              )}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: {
                    ...params,
                    conditions: {
                      op: "and",
                      rules: [
                        {
                          field:
                            (
                              params.conditions as {
                                rules?: { field?: string }[];
                              }
                            )?.rules?.[0]?.field || "",
                          op: "eq",
                          value: e.target.value,
                        },
                      ],
                    },
                  },
                })
              }
            />
          </div>
        ) : null}

        {data.actionType === "agent.run" ? (
          <div className="space-y-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Agent</span>
              <select
                className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
                value={String(params.agent_id || "")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, agent_id: e.target.value },
                  })
                }
              >
                <option value="">Select agent…</option>
                {hubAgents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">
                Or agent ID (UUID)
              </span>
              <input
                className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
                placeholder="UUID of hub/studio agent"
                value={String(params.agent_id || "")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, agent_id: e.target.value },
                  })
                }
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-slate-500">Prompt</span>
              <textarea
                className="min-h-[80px] w-full rounded-[6px] border border-slate-200 px-3 py-2 text-sm"
                value={String(params.prompt || params.message || "")}
                onChange={(e) =>
                  onChange({
                    ...data,
                    params: { ...params, prompt: e.target.value },
                  })
                }
              />
            </label>
          </div>
        ) : null}

        {data.actionType === "approval.request" ? (
          <div className="space-y-2">
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              placeholder="Approval title"
              value={String(params.title || "")}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: { ...params, title: e.target.value },
                })
              }
            />
            <textarea
              className="min-h-[80px] w-full rounded-[6px] border border-slate-200 px-3 py-2 text-sm"
              placeholder="Approval details"
              value={String(params.body || params.message || "")}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: { ...params, body: e.target.value },
                })
              }
            />
          </div>
        ) : null}

        {data.actionType === "crm.update_property" ? (
          <div className="grid gap-2">
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              placeholder="Field"
              value={String(params.field || "")}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: { ...params, field: e.target.value },
                })
              }
            />
            <input
              className="h-9 w-full rounded-[6px] border border-slate-200 px-3 text-sm"
              placeholder="Value"
              value={String(params.value || "")}
              onChange={(e) =>
                onChange({
                  ...data,
                  params: { ...params, value: e.target.value },
                })
              }
            />
          </div>
        ) : null}
      </div>

      {data.kind !== "trigger" && onDelete ? (
        <div className="border-t border-slate-100 p-4">
          <button
            type="button"
            onClick={onDelete}
            className="h-9 w-full rounded-[6px] border border-orange-200 text-sm font-medium text-orange-600 hover:bg-orange-50"
          >
            Delete step
          </button>
        </div>
      ) : null}
    </div>
  );
}
