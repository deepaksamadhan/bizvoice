"use client";

import { memo } from "react";
import { Handle, Position, useStore, type NodeProps } from "@xyflow/react";
import { Clock, Flag, GitBranch, Plus, Sparkles, Zap } from "lucide-react";
import type { FlowNodeData } from "./flowModel";

function iconFor(kind: FlowNodeData["kind"]) {
  if (kind === "trigger") return Zap;
  if (kind === "delay") return Clock;
  if (kind === "if_else") return GitBranch;
  if (kind === "end") return Flag;
  return Sparkles;
}

function FlowNodeComponent({ id, data, selected }: NodeProps) {
  const d = data as FlowNodeData;
  const Icon = iconFor(d.kind);
  const isTrigger = d.kind === "trigger";
  const isBranch = d.kind === "if_else";
  const needsTrigger = isTrigger && !d.triggerConfigured;
  const hasOutgoing = useStore((s) => s.edges.some((e) => e.source === id));

  return (
    <div className="relative">
      <div className="mb-1.5 text-center text-[10px] font-medium tracking-wide text-slate-400">
        ID: {isTrigger ? "Trigger" : id.replace(/^action-|^step-/, "Step ")}
      </div>
      <div
        className={`w-[280px] overflow-hidden rounded-[8px] border bg-white shadow-[0_1px_3px_rgba(15,23,42,0.08)] ${
          selected
            ? "border-slate-900 ring-2 ring-slate-900/10"
            : "border-slate-200"
        }`}
      >
        {!isTrigger ? (
          <Handle
            type="target"
            position={Position.Top}
            className="!h-2.5 !w-2.5 !border-2 !border-white !bg-slate-400"
          />
        ) : null}

        <div className="border-b border-slate-100 bg-slate-50 px-3.5 py-2">
          <div className="flex items-center gap-2">
            <Icon className="h-3.5 w-3.5 text-slate-500" />
            <p className="text-xs font-semibold text-slate-700">
              {isTrigger
                ? "Trigger"
                : d.kind === "delay"
                  ? "Delay"
                  : d.kind === "if_else"
                    ? "Branch"
                    : d.kind === "end"
                      ? "End"
                      : "Action"}
            </p>
          </div>
        </div>

        <div className="px-3.5 py-3">
          {needsTrigger ? (
            <button
              type="button"
              className="text-sm font-semibold text-emerald-600 hover:underline"
              onClick={(e) => {
                e.stopPropagation();
                window.dispatchEvent(
                  new CustomEvent("bv-flow-choose-trigger", {
                    detail: { nodeId: id },
                  }),
                );
              }}
            >
              Choose trigger
            </button>
          ) : (
            <>
              <p className="text-sm font-semibold text-slate-900">
                {isTrigger ? d.subtitle || d.label : d.label}
              </p>
              {!isTrigger && d.subtitle ? (
                <p className="mt-0.5 text-xs text-slate-500">{d.subtitle}</p>
              ) : null}
              {isTrigger ? (
                <button
                  type="button"
                  className="mt-2 text-xs font-semibold text-emerald-600 hover:underline"
                  onClick={(e) => {
                    e.stopPropagation();
                    window.dispatchEvent(
                      new CustomEvent("bv-flow-choose-trigger", {
                        detail: { nodeId: id },
                      }),
                    );
                  }}
                >
                  Change trigger
                </button>
              ) : null}
            </>
          )}
        </div>

        {isBranch ? (
          <>
            <Handle
              type="source"
              id="then"
              position={Position.Bottom}
              style={{ left: "30%" }}
              className="!h-2.5 !w-2.5 !border-2 !border-white !bg-emerald-500"
            />
            <Handle
              type="source"
              id="else"
              position={Position.Bottom}
              style={{ left: "70%" }}
              className="!h-2.5 !w-2.5 !border-2 !border-white !bg-orange-500"
            />
            <div className="flex justify-between px-5 pb-2 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              <span>Yes</span>
              <span>No</span>
            </div>
          </>
        ) : d.kind !== "end" ? (
          <Handle
            type="source"
            position={Position.Bottom}
            className="!h-2.5 !w-2.5 !border-2 !border-white !bg-slate-400"
          />
        ) : null}
      </div>

      {/* HubSpot-style dangling connector + when leaf */}
      {d.kind !== "end" && !isBranch && !hasOutgoing ? (
        <div className="pointer-events-none absolute left-1/2 top-full flex -translate-x-1/2 flex-col items-center">
          <div className="h-8 w-px bg-slate-300" />
          <button
            type="button"
            title="Add action"
            className="pointer-events-auto flex h-7 w-7 items-center justify-center rounded-full border border-slate-300 bg-white text-slate-700 shadow-sm hover:border-slate-900 hover:bg-slate-900 hover:text-white"
            onClick={(e) => {
              e.stopPropagation();
              window.dispatchEvent(
                new CustomEvent("bv-flow-insert-on-edge", {
                  detail: { edgeId: "", afterId: id },
                }),
              );
            }}
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}
    </div>
  );
}

export const FlowNode = memo(FlowNodeComponent);
