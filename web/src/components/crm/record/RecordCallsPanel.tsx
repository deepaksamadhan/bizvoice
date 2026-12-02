"use client";

import { Clock3, Mic, PhoneIncoming, PhoneOutgoing } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { StatusPill } from "@/components/StatusPill";
import { fetchCallRecordingObjectUrl } from "@/lib/api/sales";
import { formatDuration, formatWhen } from "@/lib/crm/format";

export type RecordCall = {
  id: string;
  provider_call_id?: string | null;
  direction: string | null;
  from_e164: string | null;
  to_e164: string | null;
  status: string;
  started_at: string | null;
  duration_sec: number | null;
  summary?: string | null;
  recording_url?: string | null;
  recording_play_url?: string | null;
  messages?: { id: string; role: string; text: string; created_at: string | null }[];
};

export function hasRecording(call: Pick<RecordCall, "recording_url" | "recording_play_url">) {
  return Boolean(call.recording_play_url || call.recording_url);
}

type PlayerProps = { callId: string; available: boolean; onRetry?: () => void };

/** Auth-fetches the call recording into a blob URL and renders an <audio> player. */
export function CallRecordingPlayer(props: PlayerProps) {
  return <RecordingPlayerInner key={`${props.callId}-${props.available}`} {...props} />;
}

function RecordingPlayerInner({ callId, available, onRetry }: PlayerProps) {
  const [src, setSrc] = useState<string | null>(null);
  const [busy, setBusy] = useState(available);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!available) return;
    let url: string | null = null;
    let cancelled = false;
    void fetchCallRecordingObjectUrl(callId)
      .then((u) => {
        if (cancelled) {
          if (u) URL.revokeObjectURL(u);
          return;
        }
        url = u;
        setSrc(u);
        setFailed(!u);
      })
      .finally(() => !cancelled && setBusy(false));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [callId, available]);

  if (src) {
    return (
      <div className="rounded-[6px] border border-line bg-white px-3 py-2.5">
        <div className="mb-1.5 flex items-center gap-1.5 text-xs text-text-muted">
          <Mic className="h-3 w-3" />
          Recording
        </div>
        <audio controls src={src} className="w-full" preload="metadata">
          Your browser does not support audio playback.
        </audio>
      </div>
    );
  }
  if (busy) {
    return <p className="rounded-[6px] bg-bg-muted px-3 py-2 text-xs text-text-muted">Loading recording…</p>;
  }
  return (
    <div className="rounded-[6px] bg-bg-muted px-3 py-2 text-xs leading-relaxed text-text-muted">
      <p>
        {available && failed
          ? "Recording found but could not load."
          : "No recording on this call yet. Vobiz usually publishes it about a minute after hangup."}
      </p>
      {onRetry ? (
        <button type="button" onClick={onRetry} className="mt-1 text-primary underline">
          Check again
        </button>
      ) : null}
    </div>
  );
}

export function CallTranscript({ messages }: { messages: NonNullable<RecordCall["messages"]> }) {
  if (!messages.length) {
    return <p className="py-6 text-center text-xs text-text-muted">No transcript lines captured.</p>;
  }
  return (
    <div className="space-y-2">
      {messages.map((m) => {
        const agent = m.role === "assistant";
        return (
          <div key={m.id} className={`flex ${agent ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[88%] rounded-[16px] px-3 py-2 text-sm leading-relaxed ${
                agent
                  ? "rounded-br-[6px] bg-primary text-white"
                  : "rounded-bl-[6px] border border-line bg-white text-text"
              }`}
            >
              <div className={`mb-0.5 text-[11px] ${agent ? "text-white/70" : "text-text-muted"}`}>
                {agent ? "Agent" : "Caller"} · {formatWhen(m.created_at)}
              </div>
              <p className="whitespace-pre-wrap break-words">{m.text}</p>
            </div>
          </div>
        );
      })}
    </div>
  );
}

type Props<T extends RecordCall> = {
  calls: T[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onRefresh?: () => void;
  /** Extra per-call line in the list (e.g. lead call cost). */
  renderMeta?: (call: T) => ReactNode;
  /** Extra block under the player (e.g. lead cost breakdown). */
  renderDetail?: (call: T) => ReactNode;
  emptyLabel?: string;
  /**
   * `stack` (default) — list then detail, safe in the contact 3-pane layout.
   * `split` — side-by-side for wider pages (e.g. lead detail).
   */
  layout?: "stack" | "split";
};

/** Call list + recording/transcript panel shared by contact and lead records. */
export function RecordCallsPanel<T extends RecordCall>({
  calls,
  selectedId,
  onSelect,
  onRefresh,
  renderMeta,
  renderDetail,
  emptyLabel = "No voice calls matched this record yet.",
  layout = "stack",
}: Props<T>) {
  const selected = calls.find((c) => c.id === selectedId) ?? calls[0] ?? null;

  if (calls.length === 0) {
    return <p className="py-10 text-center text-sm text-text-muted">{emptyLabel}</p>;
  }

  const list = (
    <ul className="space-y-2">
      {calls.map((call) => {
        const active = selected?.id === call.id;
        const inbound = call.direction?.toLowerCase() === "inbound";
        const DirIcon = inbound ? PhoneIncoming : PhoneOutgoing;
        return (
          <li key={call.id}>
            <button
              type="button"
              onClick={() => onSelect(call.id)}
              className={`flex w-full items-start gap-3 rounded-[6px] border px-3 py-3 text-left transition ${
                active ? "border-primary bg-primary-soft" : "border-line bg-white hover:bg-bg-muted"
              }`}
            >
              <span
                className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${
                  inbound ? "bg-green-soft text-green" : "bg-cyan-soft text-cyan"
                }`}
              >
                <DirIcon className="h-4 w-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-sm capitalize text-text">{call.direction || "Call"}</span>
                  <span className="text-xs text-text-muted">{call.status}</span>
                  {hasRecording(call) ? (
                    <span className="inline-flex items-center gap-1 rounded-[6px] bg-violet-soft px-1.5 py-0.5 text-[10px] text-violet">
                      <Mic className="h-2.5 w-2.5" />
                      Rec
                    </span>
                  ) : null}
                </span>
                <span className="mt-0.5 block truncate text-xs text-text-muted">
                  {call.from_e164 || "?"} → {call.to_e164 || "?"}
                </span>
                <span className="mt-1 flex items-center gap-2 text-xs text-text-muted">
                  <Clock3 className="h-3 w-3" />
                  {formatWhen(call.started_at)} · {formatDuration(call.duration_sec)}
                  {renderMeta?.(call)}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );

  const detail = selected ? (
    <section className="flex min-h-0 flex-col overflow-hidden rounded-[6px] border border-line bg-white">
      <div className="space-y-2 border-b border-line bg-bg-muted/60 p-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm text-text">Recording &amp; transcript</h3>
          <StatusPill tone={selected.direction?.toLowerCase() === "inbound" ? "success" : "info"}>
            {selected.direction}
          </StatusPill>
        </div>
        <CallRecordingPlayer
          callId={selected.id}
          available={hasRecording(selected)}
          onRetry={onRefresh}
        />
        {selected.summary ? (
          <p className="rounded-[6px] bg-white px-3 py-2 text-xs leading-relaxed text-text">
            {selected.summary}
          </p>
        ) : null}
        {renderDetail?.(selected)}
      </div>
      <div className="max-h-[min(52vh,520px)] overflow-y-auto bg-[#f7f9fc] p-3">
        <CallTranscript messages={selected.messages ?? []} />
      </div>
    </section>
  ) : null;

  if (layout === "split") {
    return (
      <div className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(280px,380px)]">
        <div className="min-w-0">{list}</div>
        <div className="min-w-0">{detail}</div>
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="min-w-0">{list}</div>
      <div className="min-w-0">{detail}</div>
    </div>
  );
}
