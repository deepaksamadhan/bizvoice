"use client";

import { useCallback, useState } from "react";
import { placeOutboundCall } from "@/lib/api/platform";
import { getCall } from "@/lib/api/voice";
import { errMessage } from "@/lib/crm/format";

const LIVE_CALL_STATUSES = new Set(["queued", "ringing", "active"]);
const TERMINAL_CALL_STATUSES = new Set([
  "completed",
  "missed",
  "failed",
  "busy",
  "canceled",
  "cancelled",
]);

type DialOptions = {
  purpose: string;
  metadata: Record<string, unknown>;
  /** Called after the call is placed and again when it settles. */
  onUpdate?: (callId: string | null) => void | Promise<void>;
};

/**
 * Place an outbound AI call and poll its status every 2s (up to 80s) so the
 * UI can show ringing → connected → ended instead of a stuck button.
 */
export function useOutboundDial() {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const dial = useCallback(async (phone: string, opts: DialOptions) => {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await placeOutboundCall({
        to: phone,
        purpose: opts.purpose,
        metadata: opts.metadata,
      });
      const callId = result?.id ?? null;
      setNotice(`Ringing ${phone}… pick up to connect.`);
      await opts.onUpdate?.(callId);
      if (!callId) {
        setNotice(`Dial placed to ${phone}. Check Calls for status.`);
        return;
      }
      for (let i = 0; i < 40; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        try {
          const body = await getCall(callId);
          const status = (body.call?.status || "").toLowerCase();
          if (status === "active") {
            setNotice(`Connected — talking to ${phone}.`);
            await opts.onUpdate?.(callId);
            return;
          }
          if (TERMINAL_CALL_STATUSES.has(status)) {
            if (status === "missed") {
              setNotice(`No answer on ${phone} (missed).`);
            } else if (status === "failed") {
              setNotice(null);
              setError(
                `Outbound failed to ${phone}. Check Vobiz SIP trunk / SRTP / caller ID.`,
              );
            } else {
              setNotice(`Call ended (${status}).`);
            }
            await opts.onUpdate?.(callId);
            return;
          }
          if (LIVE_CALL_STATUSES.has(status)) {
            setNotice(
              status === "ringing" ? `Ringing ${phone}…` : `Call ${status} on ${phone}…`,
            );
          }
        } catch {
          /* keep polling through transient errors */
        }
      }
      setNotice(`Still ringing ${phone} — see Live calls for the latest status.`);
      await opts.onUpdate?.(callId);
    } catch (err) {
      setError(
        errMessage(
          err,
          "Call failed — check voice.outbound permission, SIP trunk, and number",
        ),
      );
    } finally {
      setBusy(false);
    }
  }, []);

  const clear = useCallback(() => {
    setNotice(null);
    setError(null);
  }, []);

  return { dial, busy, notice, error, clear };
}
