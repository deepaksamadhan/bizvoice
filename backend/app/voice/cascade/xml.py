"""Vobiz Answer XML for bidirectional Stream (Phase 1)."""

from __future__ import annotations

import html
from urllib.parse import urlencode


def http_to_ws_url(public_http_url: str) -> str:
    """https://host → wss://host; http://host → ws://host."""
    base = (public_http_url or "").strip().rstrip("/")
    if base.startswith("https://"):
        return "wss://" + base.removeprefix("https://")
    if base.startswith("http://"):
        return "ws://" + base.removeprefix("http://")
    if base.startswith("wss://") or base.startswith("ws://"):
        return base
    return f"wss://{base}" if base else ""


def build_stream_answer_xml(
    *,
    public_base_url: str,
    call_uuid: str,
    voice_call_id: str | None = None,
    from_e164: str | None = None,
    to_e164: str | None = None,
    content_type: str = "audio/x-l16;rate=8000",
    stream_path: str = "/ws/voice/cascade",
    status_path: str = "/webhooks/vobiz/stream-status",
    record: bool = True,
    record_callback_path: str = "/webhooks/vobiz",
    max_record_sec: int = 3600,
) -> str:
    """
    Answer URL body: optional full-session Record + bidirectional Stream.

    Record (recordSession=true, redirect=false) runs alongside Stream so the
    whole call is captured; RecordStop posts to the trunk webhook with the file URL.
    """
    base = (public_base_url or "").strip().rstrip("/")
    qs = urlencode(
        {
            k: v
            for k, v in {
                "call_uuid": call_uuid or "",
                "vcid": voice_call_id or "",
                "from": from_e164 or "",
                "to": to_e164 or "",
            }.items()
            if v
        }
    )
    ws_base = http_to_ws_url(base)
    ws_url = f"{ws_base}{stream_path}"
    if qs:
        ws_url = f"{ws_url}?{qs}"

    status_url = f"{base}{status_path}"
    ct = html.escape(content_type, quote=True)
    status_esc = html.escape(status_url, quote=True)
    ws_esc = html.escape(ws_url, quote=False)

    record_block = ""
    if record and base:
        cb = html.escape(f"{base}{record_callback_path}", quote=True)
        max_len = max(60, int(max_record_sec or 3600))
        record_block = (
            "  <Record\n"
            '      recordSession="true"\n'
            '      redirect="false"\n'
            '      playBeep="false"\n'
            f'      maxLength="{max_len}"\n'
            '      fileFormat="mp3"\n'
            f'      callbackUrl="{cb}"\n'
            '      callbackMethod="POST"/>\n'
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        f"{record_block}"
        "  <Stream\n"
        '      bidirectional="true"\n'
        '      keepCallAlive="true"\n'
        '      audioTrack="inbound"\n'
        f'      contentType="{ct}"\n'
        f'      statusCallbackUrl="{status_esc}"\n'
        '      statusCallbackMethod="POST">\n'
        f"    {ws_esc}\n"
        "  </Stream>\n"
        "</Response>\n"
    )
