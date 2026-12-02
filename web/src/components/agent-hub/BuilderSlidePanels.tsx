"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import {
  ACCESS_OPTIONS,
  ACTION_TABS,
  ACTION_TYPES,
  CONNECTOR_ACTIONS,
  CONTEXT_TABS,
  DEFAULT_ACTIONS,
  DEFAULT_CONTEXT_VAULTS,
  HUBSPOT_ACTIONS,
  INPUT_TYPES,
  type ActionTab,
  type ActionType,
  type CatalogAction,
  type ContextTab,
} from "@/lib/agent-hub/builderCatalog";
import type { AgentPlan, AgentPlanItem } from "@/lib/api/agentHub";
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/Sheet";

export type BuilderPanel = "action" | "context" | "input" | "permissions" | null;

type Props = {
  panel: BuilderPanel;
  onClose: () => void;
  plan: AgentPlan;
  onPlanChange: (plan: AgentPlan) => void;
};

function addItem(
  items: AgentPlanItem[] | undefined,
  item: AgentPlanItem,
): AgentPlanItem[] {
  const list = items || [];
  if (list.some((x) => x.id === item.id || x.label === item.label)) return list;
  return [...list, item];
}

export function BuilderSlidePanels({ panel, onClose, plan, onPlanChange }: Props) {
  const [actionTab, setActionTab] = useState<ActionTab>("HubSpot");
  const [actionType, setActionType] = useState<ActionType | "">("");
  const [actionSearch, setActionSearch] = useState("");
  const [contextTab, setContextTab] = useState<ContextTab>("Default");
  const [vaultSearch, setVaultSearch] = useState("");
  const [inputType, setInputType] = useState<string>("Company");
  const [inputLabel, setInputLabel] = useState("");

  const actionList = useMemo(() => {
    let list: CatalogAction[] = [];
    if (actionTab === "HubSpot") list = HUBSPOT_ACTIONS;
    else if (actionTab === "Default") list = DEFAULT_ACTIONS;
    else list = CONNECTOR_ACTIONS;
    if (actionType) list = list.filter((a) => a.type === actionType);
    const q = actionSearch.trim().toLowerCase();
    if (q) list = list.filter((a) => a.label.toLowerCase().includes(q));
    return list;
  }, [actionTab, actionType, actionSearch]);

  const selectedActionIds = useMemo(
    () => new Set((plan.actions || []).map((a) => a.id)),
    [plan.actions],
  );

  const selectedVaults = useMemo(
    () => new Set((plan.context || []).map((c) => c.label)),
    [plan.context],
  );

  if (!panel) return null;

  function toggleAction(action: CatalogAction) {
    const id = action.id;
    const existing = plan.actions || [];
    if (selectedActionIds.has(id)) {
      onPlanChange({
        ...plan,
        actions: existing.filter((a) => a.id !== id),
      });
      return;
    }
    onPlanChange({
      ...plan,
      actions: addItem(existing, {
        id,
        label: action.label,
        approval_required: action.approval_required,
      }),
    });
  }

  function toggleVault(label: string) {
    const existing = plan.context || [];
    const id = `vault-${label.replace(/\s+/g, "-").toLowerCase()}`;
    if (selectedVaults.has(label)) {
      onPlanChange({
        ...plan,
        context: existing.filter((c) => c.label !== label),
      });
      return;
    }
    onPlanChange({
      ...plan,
      context: addItem(existing, { id, label }),
    });
  }

  const vaultsFiltered = DEFAULT_CONTEXT_VAULTS.filter((v) =>
    v.toLowerCase().includes(vaultSearch.trim().toLowerCase()),
  );

  return (
    <Sheet open={Boolean(panel)} onOpenChange={(next) => !next && onClose()}>
      <SheetContent side="right" className="max-w-md">
        <SheetHeader>
          <SheetTitle>
            {panel === "action"
              ? "Add action"
              : panel === "context"
                ? "Add context"
                : panel === "input"
                  ? "Add input"
                  : "Set permissions"}
          </SheetTitle>
        </SheetHeader>

        <SheetBody className="p-4">
          {panel === "action" ? (
            <>
              <div className="mb-3 flex gap-1 border-b border-slate-100 pb-2">
                {ACTION_TABS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setActionTab(t)}
                    className={`rounded-[6px] px-2 py-1 text-xs font-medium ${
                      actionTab === t ? "bg-slate-900 text-white" : "text-slate-600"
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
              <label className="mb-2 block text-xs text-slate-500">
                Types
                <select
                  value={actionType}
                  onChange={(e) =>
                    setActionType(e.target.value as ActionType | "")
                  }
                  className="mt-1 h-9 w-full rounded-[6px] border border-slate-200 px-2 text-sm"
                >
                  <option value="">All types</option>
                  {ACTION_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <div className="relative mb-3">
                <Search className="absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                <input
                  value={actionSearch}
                  onChange={(e) => setActionSearch(e.target.value)}
                  placeholder="Search actions"
                  className="h-9 w-full rounded-[6px] border border-slate-200 pl-8 pr-2 text-sm"
                />
              </div>
              <ul className="space-y-1">
                {actionList.map((a) => (
                  <li key={a.id}>
                    <label className="flex cursor-pointer items-start gap-2 rounded-[6px] px-2 py-2 hover:bg-slate-50">
                      <input
                        type="checkbox"
                        checked={selectedActionIds.has(a.id)}
                        onChange={() => toggleAction(a)}
                        className="mt-0.5"
                      />
                      <span className="text-sm text-slate-800">
                        {a.label}
                        {a.beta ? (
                          <span className="ml-1 text-[10px] font-bold text-violet-600">
                            Beta
                          </span>
                        ) : null}
                        {a.approval_required ? (
                          <span className="ml-1 rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                            Approval required
                          </span>
                        ) : null}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </>
          ) : null}

          {panel === "context" ? (
            <>
              <div className="mb-3 flex gap-1 border-b border-slate-100 pb-2">
                {CONTEXT_TABS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setContextTab(t)}
                    className={`rounded-[6px] px-2 py-1 text-xs font-medium ${
                      contextTab === t ? "bg-slate-900 text-white" : "text-slate-600"
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
              {contextTab === "Default" ? (
                <>
                  <p className="mb-2 text-xs font-semibold text-slate-600">
                    Default Knowledge Vaults
                  </p>
                  <div className="relative mb-2">
                    <Search className="absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                    <input
                      value={vaultSearch}
                      onChange={(e) => setVaultSearch(e.target.value)}
                      placeholder="Search by vault name or description"
                      className="h-9 w-full rounded-[6px] border border-slate-200 pl-8 pr-2 text-sm"
                    />
                  </div>
                  <ul className="space-y-1">
                    {vaultsFiltered.map((v) => (
                      <li key={v}>
                        <label className="flex items-center gap-2 px-2 py-2 text-sm">
                          <input
                            type="checkbox"
                            checked={selectedVaults.has(v)}
                            onChange={() => toggleVault(v)}
                          />
                          {v}
                        </label>
                      </li>
                    ))}
                  </ul>
                </>
              ) : null}
              {contextTab === "Custom" ? (
                <div className="py-8 text-center">
                  <p className="text-sm text-slate-500">No knowledge vaults found</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Create a Knowledge Vault to add it here.
                  </p>
                  <Link
                    href="/app/knowledge"
                    className="mt-4 inline-flex h-9 items-center rounded-[6px] bg-primary px-4 text-sm font-bold text-white"
                  >
                    Create
                  </Link>
                </div>
              ) : null}
              {contextTab === "Integrations" ? (
                <p className="text-sm text-slate-500">
                  Connect connectors in{" "}
                  <Link href="/app/integrations" className="font-semibold text-info">
                    Integrations
                  </Link>{" "}
                  to use them as agent actions.
                </p>
              ) : null}
            </>
          ) : null}

          {panel === "input" ? (
            <>
              <label className="block text-xs text-slate-500">
                Input type
                <select
                  value={inputType}
                  onChange={(e) => setInputType(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-slate-200 px-2 text-sm"
                >
                  {INPUT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label className="mt-3 block text-xs text-slate-500">
                Label
                <input
                  value={inputLabel}
                  onChange={(e) => setInputLabel(e.target.value)}
                  className="mt-1 h-9 w-full rounded-[6px] border border-slate-200 px-2 text-sm"
                />
              </label>
              <button
                type="button"
                onClick={() => {
                  const label = inputLabel.trim() || inputType;
                  const id = `input-${Date.now()}`;
                  onPlanChange({
                    ...plan,
                    inputs: addItem(plan.inputs, { id, label }),
                  });
                  setInputLabel("");
                  onClose();
                }}
                className="mt-4 h-9 w-full rounded-[6px] bg-[#2e475d] text-sm font-bold text-white"
              >
                Add input
              </button>
            </>
          ) : null}

          {panel === "permissions" ? (
            <>
              <p className="mb-3 text-xs text-slate-500">
                Only admins can run
              </p>
              <label className="mb-4 flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={plan.permissions?.only_admins_can_run ?? false}
                  onChange={(e) =>
                    onPlanChange({
                      ...plan,
                      permissions: {
                        ...plan.permissions,
                        only_admins_can_run: e.target.checked,
                      },
                    })
                  }
                />
                Restrict runs to admins
              </label>
              <p className="mb-2 text-xs font-semibold text-slate-600">
                Set permissions
              </p>
              <ul className="space-y-2">
                {ACCESS_OPTIONS.map((opt) => (
                  <li key={opt}>
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="radio"
                        name="access"
                        checked={(plan.access || ACCESS_OPTIONS[0]) === opt}
                        onChange={() =>
                          onPlanChange({ ...plan, access: opt })
                        }
                        className="mt-1"
                      />
                      {opt}
                    </label>
                  </li>
                ))}
              </ul>
              <label className="mt-4 block text-xs text-slate-500">
                Monthly run limit (credits)
                <input
                  type="number"
                  min={0}
                  placeholder="No limit"
                  value={
                    plan.permissions?.run_limit != null
                      ? String(plan.permissions.run_limit)
                      : ""
                  }
                  onChange={(e) => {
                    const raw = e.target.value.trim();
                    const run_limit = raw === "" ? null : Number(raw);
                    onPlanChange({
                      ...plan,
                      permissions: {
                        ...plan.permissions,
                        run_limit:
                          run_limit != null && !Number.isNaN(run_limit)
                            ? run_limit
                            : null,
                      },
                    });
                  }}
                  className="mt-1 h-9 w-full rounded-[6px] border border-slate-200 px-2 text-sm"
                />
              </label>
            </>
          ) : null}
        </SheetBody>

        {panel !== "input" ? (
          <div className="shrink-0 border-t border-slate-200 p-4">
            <button
              type="button"
              onClick={onClose}
              className="h-9 w-full rounded-[6px] bg-[#2e475d] text-sm font-bold text-white"
            >
              Done
            </button>
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}