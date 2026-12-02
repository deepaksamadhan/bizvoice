"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Phone } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { Button, Panel } from "@/components/ui";
import { ApiError } from "@/lib/api/client";
import {
  getVoiceEngines,
  getVoiceTestCallReport,
  setProductionVoiceEngine,
  startVoiceTestCall,
  type TestCallReport,
  type VoiceEngineInfo,
  type VoiceEnginesCatalog,
} from "@/lib/api/voiceEngines";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function selectionTone(
  selection: string,
): "success" | "info" | "muted" | "warn" {
  if (selection === "active_for_production") return "success";
  if (selection === "available_for_testing") return "info";
  if (selection === "not_configured" || selection === "not_implemented") {
    return "warn";
  }
  return "muted";
}

function selectionLabel(selection: string): string {
  if (selection === "active_for_production") return "Production";
  if (selection === "available_for_testing") return "Available";
  if (selection === "not_configured") return "Not configured";
  if (selection === "not_implemented") return "Coming soon";
  return selection;
}

function engineActionBlocked(info: VoiceEngineInfo | undefined): boolean {
  if (!info) return true;
  return (
    info.status === "not_configured" || info.status === "not_implemented"
  );
}

function money(
  amount: number | null | undefined,
  currency: string | null | undefined,
): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  const cur = (currency || "USD").toUpperCase();
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: cur,
      maximumFractionDigits: 4,
    }).format(amount);
  } catch {
    return `${amount} ${cur}`;
  }
}

function costLabel(info: VoiceEngineInfo): string {
  if (info.estimated_cost_per_minute?.label) {
    return info.estimated_cost_per_minute.label;
  }
  if (info.engine === "premium_realtime") return "Usage-based";
  return "—";
}

function EngineCard({
  info,
  selected,
  onSelect,
}: {
  info: VoiceEngineInfo;
  selected: boolean;
  onSelect: () => void;
}) {
  const hardDisabled = info.status === "not_configured";
  const isProd = info.selection === "active_for_production";

  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={hardDisabled}
      className={`flex h-full w-full flex-col rounded-[10px] border bg-white p-6 text-left transition ${
        selected
          ? "border-primary bg-primary-soft/40 shadow-[0_0_0_3px_var(--color-primary-soft,rgba(59,130,246,0.12))]"
          : "border-line hover:border-line-strong"
      } ${hardDisabled ? "cursor-not-allowed opacity-55" : ""}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-text-soft">
            {info.tagline || info.architecture}
          </p>
          <h2 className="display mt-1.5 text-[20px] font-medium tracking-tight text-text">
            {info.label}
          </h2>
        </div>
        <StatusPill tone={selectionTone(info.selection)}>
          {selectionLabel(info.selection)}
        </StatusPill>
      </div>

      <p className="mt-3 max-w-prose text-sm leading-relaxed text-text-muted">
        {info.description || info.architecture}
      </p>

      <div className="mt-5 flex flex-wrap gap-2">
        <span className="rounded-[6px] bg-bg-muted px-2.5 py-1 text-xs text-text-muted">
          {info.inbound_api === "cascade" ? "Stream" : "Realtime"}
        </span>
        <span className="rounded-[6px] bg-bg-muted px-2.5 py-1 text-xs font-medium text-text">
          {costLabel(info)}
        </span>
      </div>

      <div className="mt-auto border-t border-line pt-4">
        <p className="text-[11px] uppercase tracking-wide text-text-soft">
          Models
        </p>
        <p className="mt-1 break-words font-mono text-[11px] leading-relaxed text-text-muted">
          {info.model || "—"}
        </p>
        {info.webhook_hint && isProd ? (
          <p className="mt-3 text-xs leading-relaxed text-text-soft">
            {info.webhook_hint}
          </p>
        ) : null}
        {info.status !== "available" && info.notes ? (
          <p className="mt-3 text-xs leading-relaxed text-orange">
            {info.notes}
          </p>
        ) : null}
      </div>
    </button>
  );
}

function TestReportPanel({ report }: { report: TestCallReport }) {
  return (
    <Panel className="space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="display text-[18px] font-medium tracking-tight text-text">
          Test call report
        </h2>
        <StatusPill tone={report.success ? "success" : "warn"}>
          {report.status}
        </StatusPill>
      </div>
      <p className="text-xs leading-relaxed text-text-soft">{report.limitation}</p>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <dt className="text-xs text-text-soft">Engine</dt>
          <dd className="mt-0.5 text-sm font-medium text-text">
            {report.engine_label}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-text-soft">Duration</dt>
          <dd className="mt-0.5 text-sm text-text">
            {report.duration_sec != null ? `${report.duration_sec}s` : "—"}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-text-soft">To</dt>
          <dd className="mt-0.5 font-mono text-sm text-text">
            {report.to_e164 || "—"}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-text-soft">AI cost</dt>
          <dd className="mt-0.5 text-sm text-text">
            {money(
              typeof report.ai_cost?.amount === "number"
                ? report.ai_cost.amount
                : null,
              typeof report.ai_cost?.currency === "string"
                ? report.ai_cost.currency
                : "USD",
            )}
          </dd>
        </div>
        {report.economy_quote ? (
          <div>
            <dt className="text-xs text-text-soft">Customer quote</dt>
            <dd className="mt-0.5 text-sm text-text">
              {money(
                typeof report.economy_quote.amount === "number"
                  ? report.economy_quote.amount
                  : null,
                typeof report.economy_quote.currency === "string"
                  ? report.economy_quote.currency
                  : "INR",
              )}
            </dd>
          </div>
        ) : null}
        <div>
          <dt className="text-xs text-text-soft">Telephony</dt>
          <dd className="mt-0.5 text-sm text-text">
            {typeof report.telephony_cost?.amount === "number"
              ? money(
                  report.telephony_cost.amount,
                  typeof report.telephony_cost.currency === "string"
                    ? report.telephony_cost.currency
                    : "INR",
                )
              : ["active", "ringing", "queued"].includes(report.status)
                ? "In progress…"
                : "Waiting for hangup…"}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-text-soft">Total</dt>
          <dd className="mt-0.5 text-sm font-medium text-text">
            {report.total_estimated_cost.amount != null
              ? money(
                  report.total_estimated_cost.amount,
                  report.total_estimated_cost.currency,
                )
              : report.total_estimated_cost.by_currency &&
                  Object.keys(report.total_estimated_cost.by_currency).length
                ? Object.entries(report.total_estimated_cost.by_currency)
                    .map(([cur, amt]) => money(amt, cur))
                    .join(" + ")
                : "—"}
          </dd>
        </div>
      </dl>
      <p className="text-xs text-text-soft">
        Test call — production engine was not changed.
      </p>
      {report.error || report.hangup_cause ? (
        <p className="rounded-[8px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
          {report.error || report.hangup_cause}
          {report.hangup_source ? ` · ${report.hangup_source}` : ""}
        </p>
      ) : null}
    </Panel>
  );
}

export default function VoiceSettingsPage() {
  const { ready, tenantId } = useAuth();
  const [catalog, setCatalog] = useState<VoiceEnginesCatalog | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [testOpen, setTestOpen] = useState(false);
  const [testTo, setTestTo] = useState("");
  const [testBusy, setTestBusy] = useState(false);
  const [testStatus, setTestStatus] = useState<string | null>(null);
  const [testReport, setTestReport] = useState<TestCallReport | null>(null);
  const [testLimitation, setTestLimitation] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollCountRef = useRef(0);

  const stopPoll = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    pollCountRef.current = 0;
  }, []);

  const load = useCallback(async () => {
    try {
      const data = await getVoiceEngines();
      setCatalog(data);
      setPicked((prev) => {
        if (prev && data.engines.some((e) => e.engine === prev)) return prev;
        return data.production_engine;
      });
      setError(null);
    } catch (err) {
      setError(errMessage(err, "Failed to load voice engines"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => () => stopPoll(), [stopPoll]);

  async function confirmSetProduction() {
    if (!picked) return;
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const res = await setProductionVoiceEngine(picked);
      setNotice(
        res.unchanged
          ? "Production engine unchanged."
          : `Production set to ${selectedInfo?.label || res.production_engine}.`,
      );
      setConfirmOpen(false);
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not switch production engine"));
    } finally {
      setBusy(false);
    }
  }

  async function pollReport(callId: string) {
    try {
      pollCountRef.current += 1;
      const res = await getVoiceTestCallReport(callId);
      setTestStatus(res.status);
      setTestReport(res.report);
      const terminal = [
        "completed",
        "failed",
        "transferred",
        "busy",
        "no-answer",
        "canceled",
        "cancelled",
      ].includes(res.status);
      if (terminal && (!res.telephony_pending || pollCountRef.current >= 24)) {
        stopPoll();
        setTestBusy(false);
      } else if (terminal) {
        setTestBusy(false);
      }
    } catch (err) {
      setError(errMessage(err, "Could not load test report"));
      stopPoll();
      setTestBusy(false);
    }
  }

  async function confirmTestCall() {
    if (!picked || !testTo.trim()) return;
    setTestBusy(true);
    setError(null);
    setNotice(null);
    setTestReport(null);
    setTestStatus("starting");
    stopPoll();
    try {
      const res = await startVoiceTestCall({
        engine: picked,
        to: testTo.trim(),
        confirm: true,
      });
      setTestLimitation(res.limitation || null);
      setTestStatus(res.status);
      setTestOpen(false);
      setNotice(`Test call started · production unchanged`);
      pollRef.current = setInterval(() => {
        void pollReport(res.id);
      }, 2500);
      void pollReport(res.id);
    } catch (err) {
      setError(errMessage(err, "Could not start test call"));
      setTestBusy(false);
      setTestStatus(null);
    }
  }

  const selectedInfo = catalog?.engines.find((e) => e.engine === picked);
  const isProd = picked === catalog?.production_engine;
  const canTest =
    Boolean(picked) &&
    !engineActionBlocked(selectedInfo) &&
    Boolean(catalog?.voice_enabled) &&
    !testBusy;

  const prodLabel =
    catalog?.engines.find((e) => e.engine === catalog.production_engine)
      ?.label || catalog?.production_engine;

  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-10">
      <PageHeader
        title="Voice settings"
        description="Pick the AI voice stack for live calls, or place an isolated test without changing production."
      />

      {error ? (
        <p className="rounded-[8px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-[8px] border border-line bg-green-soft px-4 py-3 text-sm text-green">
          {notice}
        </p>
      ) : null}

      {!catalog?.voice_enabled ? (
        <p className="rounded-[8px] border border-orange-soft bg-orange-soft px-4 py-3 text-sm text-orange">
          Voice is disabled for this tenant. Enable it under{" "}
          <Link href="/app/settings" className="font-medium underline">
            Settings
          </Link>
          .
        </p>
      ) : null}

      <section className="grid gap-4 md:grid-cols-2">
        {(catalog?.engines || []).map((info) => (
          <EngineCard
            key={info.engine}
            info={info}
            selected={picked === info.engine}
            onSelect={() => setPicked(info.engine)}
          />
        ))}
      </section>

      <Panel className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-wide text-text-soft">
            Production
          </p>
          <p className="mt-0.5 text-sm font-medium text-text">
            {prodLabel || "—"}
          </p>
          {picked && !isProd ? (
            <p className="mt-1 text-xs text-text-muted">
              Selected: {selectedInfo?.label || picked}
              {testStatus ? ` · Test: ${testStatus}` : ""}
            </p>
          ) : testStatus ? (
            <p className="mt-1 text-xs text-text-muted">Test: {testStatus}</p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            disabled={!canTest}
            onClick={() => setTestOpen(true)}
          >
            <Phone className="h-4 w-4" />
            {testBusy ? "Test in progress…" : "Test call"}
          </Button>
          <Button
            disabled={
              !picked || isProd || busy || engineActionBlocked(selectedInfo)
            }
            onClick={() => setConfirmOpen(true)}
          >
            Set as production
          </Button>
        </div>
      </Panel>

      {testLimitation && !testReport ? (
        <p className="rounded-[8px] border border-line bg-bg-muted px-4 py-3 text-xs text-text-muted">
          {testLimitation}
        </p>
      ) : null}

      {testReport ? <TestReportPanel report={testReport} /> : null}

      {confirmOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-[10px] border border-line bg-white p-6 shadow-[var(--shadow-md)]">
            <h2 className="display text-[18px] font-medium tracking-tight text-text">
              Switch production engine?
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-text-muted">
              New calls will use{" "}
              <span className="font-medium text-text">
                {selectedInfo?.label || picked}
              </span>
              . Active calls keep their current engine.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => setConfirmOpen(false)}
              >
                Cancel
              </Button>
              <Button
                disabled={busy}
                onClick={() => void confirmSetProduction()}
              >
                {busy ? "Saving…" : "Confirm"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {testOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-[10px] border border-line bg-white p-6 shadow-[var(--shadow-md)]">
            <h2 className="display text-[18px] font-medium tracking-tight text-text">
              Place a test call
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-text-muted">
              Dial with{" "}
              <span className="font-medium text-text">
                {selectedInfo?.label || picked}
              </span>{" "}
              without changing production.
            </p>
            <label className="mt-4 block text-sm text-text">
              Destination (E.164)
              <input
                value={testTo}
                onChange={(e) => setTestTo(e.target.value)}
                placeholder="+9198…"
                className="mt-1.5 h-10 w-full rounded-[8px] border border-line bg-white px-3 font-mono text-sm outline-none focus:border-line-strong"
              />
            </label>
            <div className="mt-5 flex justify-end gap-2">
              <Button
                variant="secondary"
                disabled={testBusy}
                onClick={() => setTestOpen(false)}
              >
                Cancel
              </Button>
              <Button
                disabled={testBusy || testTo.trim().length < 8}
                onClick={() => void confirmTestCall()}
              >
                {testBusy ? "Dialing…" : "Confirm & dial"}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
