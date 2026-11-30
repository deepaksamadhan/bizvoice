"""Detect caller language preference from transcript text."""

from __future__ import annotations

import re

_HINDI_HINTS = re.compile(
    r"(?i)\b("
    r"hindi|हिंदी|हिन्दी|hinglish|"
    r"hindi\s*(mein|me|m[eé]|bolo|bolenge|karenge|chahiye|please)|"
    r"हिंदी\s*(में|मे)|"
    r"sirf\s*hindi|only\s*hindi"
    r")\b"
)
_ENGLISH_HINTS = re.compile(
    r"(?i)\b("
    r"english|angrezi|अंग्रेजी|"
    r"english\s*(mein|me|please|bolo|bolenge|karenge)|"
    r"only\s*english|sirf\s*english"
    r")\b"
)


def detect_language_preference(text: str | None) -> str | None:
    """Return 'hi', 'en', or None from a short caller utterance."""
    raw = (text or "").strip()
    if not raw:
        return None
    hi = bool(_HINDI_HINTS.search(raw))
    en = bool(_ENGLISH_HINTS.search(raw))
    if hi and not en:
        return "hi"
    if en and not hi:
        return "en"
    # Devanagari script strongly implies Hindi even without the word "Hindi"
    if re.search(r"[\u0900-\u097F]", raw) and not en:
        return "hi"
    return None


def language_lock_instructions(lang: str) -> str:
    if lang == "hi":
        return (
            "LANGUAGE LOCK: The caller chose Hindi. From now on speak ONLY in "
            "simple conversational Hindi (Hinglish OK for names/emails). "
            "Do NOT reply in English. Short sentences. Confirm briefly in Hindi, "
            "then continue the flow (lookup_caller / lead questions) in Hindi."
        )
    return (
        "LANGUAGE LOCK: The caller chose English. From now on speak ONLY in "
        "clear Indian English. Do NOT switch to Hindi unless they ask. "
        "Short sentences. Confirm briefly, then continue the flow."
    )
