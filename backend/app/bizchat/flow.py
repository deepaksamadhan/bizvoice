"""Minimal keyword/menu flow runner for WhatsApp Agent Foundation.

config_json shape (example)::

    {
      "steps": [
        {
          "id": "menu",
          "match": ["hi", "hello", "menu", "start"],
          "reply": "Reply 1 for sales, 2 for support.",
          "next": null
        },
        {
          "id": "sales",
          "match": ["1", "sales"],
          "reply": "Thanks — a sales specialist will message you shortly."
        }
      ],
      "fallback_to_ai": true
    }

Returns (reply, matched). When unmatched and fallback_to_ai is true, caller
should continue with the AI path (hybrid). Pure flow mode returns a soft
fallback string when no step matches.
"""

from __future__ import annotations

from typing import Any


def run_flow_reply(
    config_json: dict[str, Any] | None,
    *,
    message_text: str,
    contact_name: str | None = None,
) -> tuple[str | None, bool]:
    """
    Try to match inbound text against flow steps.

    Returns (reply_text, matched). reply_text is None when unmatched and
    fallback_to_ai should take over.
    """
    cfg = config_json if isinstance(config_json, dict) else {}
    steps = cfg.get("steps")
    if not isinstance(steps, list) or not steps:
        return None, False

    text = (message_text or "").strip().lower()
    fallback_to_ai = bool(cfg.get("fallback_to_ai", True))
    name = (contact_name or "").strip() or "there"

    for step in steps:
        if not isinstance(step, dict):
            continue
        matchers = step.get("match") or step.get("keywords") or []
        if isinstance(matchers, str):
            matchers = [matchers]
        if not isinstance(matchers, list):
            continue
        hit = False
        for m in matchers:
            token = str(m or "").strip().lower()
            if not token:
                continue
            if text == token or token in text.split() or text.startswith(token):
                hit = True
                break
        if not hit:
            continue
        reply = str(step.get("reply") or step.get("message") or "").strip()
        if reply:
            reply = reply.replace("{name}", name)
            return reply, True

    if fallback_to_ai:
        return None, False

    soft = str(cfg.get("no_match_reply") or "").strip()
    if soft:
        return soft.replace("{name}", name), True
    return (
        "Thanks for your message. Please reply with one of the menu options, "
        "or wait for a team member."
    ), True
