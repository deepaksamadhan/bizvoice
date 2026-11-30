"""Per-call Vobiz Stream session — Phase 2: VAD → ASR → LLM → TTS."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any
from uuid import UUID

from fastapi import WebSocket
from sqlalchemy.orm.attributes import flag_modified

from app.config import Settings, get_settings
from app.db.models.tenant import Tenant
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal
from app.tools.registry import execute_registered_tool, filter_active_tool_schemas
from app.voice.cascade.audio import (
    checkpoint_event,
    chunk_pcm,
    clear_audio_event,
    downsample_pcm16,
    generate_phase1_greeting_pcm,
    play_audio_event,
    pcm16_rms,
    ulaw_to_pcm16,
)
from app.voice.cascade.openai_pipeline import clamp_spoken
from app.voice.cascade.providers.pipeline import (
    chat_reply_for_engine,
    synthesize_for_engine,
    synthesize_stream_for_engine,
    transcribe_for_engine,
)
from app.voice.cascade.providers.sarvam_realtime_asr import SarvamRealtimeAsr
from app.voice.cascade.vad import EnergyVad
from app.voice.engines import (
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    normalize_voice_engine,
)
from app.voice.persist import append_transcript, complete_call

logger = logging.getLogger(__name__)

# Hard caps so slow Token Factory models cannot leave the caller in dead air.
_LLM_TURN_TIMEOUT_SEC = 4.0
_LLM_TURN_TIMEOUT_WITH_TOOLS_SEC = 8.0
_EMPTY_REPLY_FALLBACK = "Ji, boliye — main madad ke liye yahan hoon."
_FAQ_MISS_FALLBACK = (
    "Iske baare mein confirmed details abhi nahi hain. "
    "Main IID team tak pahuncha sakti hoon."
)
_PURPOSE_OPEN_HI = (
    "Ab mujhe batayein, aap IID ke through kis tarah ki assistance chahte hain?"
)
_PURPOSE_OPEN_EN = (
    "Now, please tell me what kind of assistance you are looking for from IID."
)
# Few neutral examples only when caller is unsure — never Membership / PMEGP.
_PURPOSE_EXAMPLES_HI = (
    "Ji, main aapko samajhne mein help karti hoon. "
    "Kya aap naya business start karna chahte hain, manufacturing mein interested hain, "
    "project report banwana chahte hain, ya existing business grow karna chahte hain?"
)
_PURPOSE_EXAMPLES_EN = (
    "Certainly, I can help you identify the right assistance. "
    "Are you planning to start a new business, interested in manufacturing, "
    "looking for a project report, or trying to grow your existing business?"
)
_SHORT_ACK_SET = {
    "haan",
    "han",
    "ha",
    "yes",
    "ok",
    "okay",
    "ji",
    "हाँ",
    "हां",
    "जी",
    "achha",
    "accha",
    "अच्छा",
    "ठीक",
    "theek",
    "thik",
}
_NEGATIVE_SET = {
    "nahi",
    "nahin",
    "no",
    "nope",
    "नही",
    "नहीं",
    "ना",
}
_UNSURE_SET = {
    "pata nahi",
    "pataanahi",
    "dont know",
    "don't know",
    "not sure",
    "samajh nahi",
    "samajhnahi",
    "kya kar sakte",
    "kya help",
    "kya services",
    "options",
    "example",
    "examples",
    "batayiye kya",
    "batao kya",
    "कुछ समझ नहीं",
    "पता नहीं",
    "नहीं पता",
}
_REQUIREMENT_HINTS = (
    "business",
    "manufacturing",
    "project report",
    "dpr",
    "loan",
    "subsidy",
    "scheme",
    "pmegp",
    "udyam",
    "msme",
    "gst",
    "franchise",
    "edp",
    "membership",
    "member",
    "expert",
    "grow",
    "growth",
    "chahiye",
    "chahta",
    "chahti",
    "start",
    "assistance",
    "help",
    "madad",
    "website",
    "web site",
    "banwana",
    "banwani",
    "banwana hai",
    "digital",
    "training",
    "consultation",
    "नया बिजनेस",
    "मैन्युफैक्चरिंग",
    "प्रोजेक्ट",
    "लोन",
    "सब्सिडी",
    "स्कीम",
    "योजना",
    "मेंबरशिप",
    "सदस्यता",
    "फ्रैंचाइज़",
    "चाहिए",
    "मदद",
    "सहायता",
    "वेबसाइट",
    "बनवानी",
    "बनवाना",
)

# ASR keyterm priming often echoes back as a fake "purpose".
_ASR_KEYTERM_ECHO = {
    "pmegp",
    "iid",
    "namaste",
    "haan",
    "ji",
    "project",
    "report",
    "udyam",
    "msme",
    "dpr",
    "edp",
    "membership",
    "yes",
    "ok",
    "okay",
}


def _norm_speech(text: str) -> str:
    # Keep letters/digits only — strip Devanagari danda । and Latin punct
    # so "हाँ।" / "हिंदी में।" match quick-reply paths.
    out: list[str] = []
    for ch in text or "":
        if ch in {"।", ".", "!", "?", ",", ";", ":", "…", "·", "'", '"', "-"}:
            continue
        if ch.isalnum() or ("\u0900" <= ch <= "\u097F") or ("\u0b00" <= ch <= "\u0b7f"):
            out.append(ch.lower())
    return "".join(out)


def _detect_language_choice(user_text: str, norm: str) -> str | None:
    """Return 'hi' / 'en' when the caller is picking a language."""
    raw = (user_text or "").lower()
    if (
        "हिंद" in (user_text or "")
        or "हिन्दी" in (user_text or "")
        or "hindi" in raw
        or "hindimein" in norm
        or norm in {"हिंदी", "हिन्दी", "हिंदीमें", "हिन्दीमें"}
    ):
        return "hi"
    if (
        "अंग्र" in (user_text or "")
        or "इंग्ल" in (user_text or "")
        or "english" in raw
        or "inglish" in raw
        or "inglish" in norm
        or norm in {"english", "inglish", "इंग्लिश", "अंग्रेजी"}
    ):
        return "en"
    return None


_QUERY_HINTS = (
    "membership",
    "member",
    "price",
    "plan",
    "cost",
    "fees",
    "fee",
    "dpr",
    "project report",
    "project",
    "loan",
    "subsidy",
    "scheme",
    "pmegp",
    "pm us",
    "pmus",
    "p m e g p",
    "franchise",
    "edp",
    "training",
    "course",
    "contact",
    "office",
    "phone",
    "email",
    "address",
    "noida",
    "lucknow",
    "iid",
    "what is",
    "kaise",
    "kya hai",
    "kitna",
    "charges",
    "executive",
    "associate",
    "enterprise",
    "corporate",
    "मेंबरशिप",
    "सदस्यता",
    "प्राइस",
    "फीस",
    "स्कीम",
    "लोन",
    "सब्सिडी",
    "फ्रैंचाइज़",
    "ट्रेनिंग",
    "कोर्स",
    "संपर्क",
    "पता",
    "क्या है",
    "कितना",
    "कैसे",
    "जानकारी",
    "query",
    "क्वेरी",
    "information",
    "details",
)


def _looks_like_query(user_text: str, norm: str) -> bool:
    raw = (user_text or "").lower()
    compact = norm.replace(" ", "")
    if "?" in (user_text or "") or "？" in (user_text or ""):
        return True
    # ASR often mangles PMEGP → "PM US" / "PMUS"
    if "pmegp" in compact or "pmus" in compact or raw.replace(".", "") in {
        "pm us",
        "p m us",
        "pm egp",
    }:
        return True
    if any(h in raw or h in (user_text or "") for h in _QUERY_HINTS):
        return True
    return False


# Clear factual ask → answer from KB (prompt §5 then §7). Not mere interest.
_FACTUAL_Q_HINTS = (
    "kya hai",
    "kitna",
    "kaise",
    "kahan",
    "kab",
    "what is",
    "how much",
    "how to",
    "tell me",
    "batao",
    "batayiye",
    "bataye",
    "details",
    "information",
    "fees",
    "fee",
    "price",
    "cost",
    "charges",
    "eligibility",
    "benefit",
    "contact",
    "address",
    "office",
    "phone",
    # Do not include bare "email" — ASR/email-update turns were dumping contact FAQ.
    "क्या है",
    "कितना",
    "कैसे",
    "कहाँ",
    "फीस",
    "प्राइस",
    "जानकारी",
    "डिटेल",
)


def _is_factual_kb_question(user_text: str, norm: str) -> bool:
    """True when caller is asking for IID facts (then answer from KB)."""
    raw = (user_text or "").lower()
    if "?" in (user_text or "") or "？" in (user_text or ""):
        return True
    if any(h in raw or h in (user_text or "") for h in _FACTUAL_Q_HINTS):
        return True
    # Short topic alone after purpose ask is often interest, not a KB question.
    return False


def _is_greeting_reopen(norm: str) -> bool:
    return norm in {
        "hello",
        "hi",
        "hey",
        "namaste",
        "namaskar",
        "हेलो",
        "नमस्ते",
        "नमस्कार",
    }


def _assistant_already_asked_name(history: list[dict[str, str]]) -> bool:
    for m in history:
        if m.get("role") != "assistant":
            continue
        c = (m.get("content") or "").lower()
        if "naam" in c or "name" in c or "नाम" in (m.get("content") or ""):
            return True
    return False


def _history_prefers_english(history: list[dict[str, str]]) -> bool:
    for m in reversed(history):
        if m.get("role") != "user":
            continue
        raw = (m.get("content") or "").lower()
        if _detect_language_choice(m.get("content") or "", _norm_speech(raw)) == "en":
            return True
        # Latin-only short turns → likely English preference
        if raw and all(ord(ch) < 128 for ch in raw if ch.isalpha()):
            if any(w in raw for w in ("yes", "okay", "please", "want", "need", "help")):
                return True
        return False
    return False


def _is_short_ack(norm: str) -> bool:
    return norm in _SHORT_ACK_SET


def _is_negative(norm: str) -> bool:
    return norm in _NEGATIVE_SET


def _is_unsure_requirement(user_text: str, norm: str) -> bool:
    raw = (user_text or "").lower()
    compact = norm.replace(" ", "")
    if norm in _UNSURE_SET or compact in {_norm_speech(x) for x in _UNSURE_SET}:
        return True
    return any(x in raw or x in norm for x in _UNSURE_SET)


def _looks_like_requirement(user_text: str, norm: str) -> bool:
    raw = (user_text or "").lower()
    if any(h in raw or h in (user_text or "") for h in _REQUIREMENT_HINTS):
        return True
    # Longer free-text after CRM is usually a real requirement.
    return len(norm) >= 12


def _is_name_introduction(user_text: str, norm: str) -> bool:
    """True for 'mera naam X hai' / 'my name is X' — never a CRM purpose."""
    raw = (user_text or "").lower()
    if re.search(
        r"(mera\s+naam|my\s+name\s+is|myself\s+|i\s+am\s+|मेरा\s+नाम|नाम\s+है)",
        raw,
        flags=re.IGNORECASE,
    ):
        return True
    # Pure name answer after name ask (short, extractable, no requirement hint).
    name = _extract_name(user_text)
    hint = any(h in raw or h in (user_text or "") for h in _REQUIREMENT_HINTS)
    if name and not hint and len(norm.split()) <= 6:
        return True
    return False


def _is_asr_keyterm_echo(user_text: str, norm: str) -> bool:
    """True for primed keyterm soup like 'हाँ, PMEGP है, IID है, Namaste, Ji'."""
    raw = (user_text or "").strip()
    if not raw:
        return False
    tokens = [
        t
        for t in re.split(r"[\s,|.।]+", raw.lower())
        if t and t not in {"hai", "hain", "he", "है", "हैं", "the", "a", "an"}
    ]
    if len(tokens) < 3:
        return False
    hits = sum(1 for t in tokens if t in _ASR_KEYTERM_ECHO or t in {"हाँ", "हां", "जी"})
    return hits >= max(3, (len(tokens) * 2) // 3)


def _confirms_cli_number(user_text: str, norm: str) -> bool:
    """True when caller confirms the CLI/party number (Hindi or English)."""
    if _is_negative(norm):
        return False
    if _is_short_ack(norm):
        return True
    raw = user_text or ""
    raw_low = raw.lower()
    # Norm drops spaces — check both raw and collapsed forms.
    markers = (
        "haan",
        "yes",
        "sahi",
        "correct",
        "bilkul",
        "isi number",
        "same number",
        "isi pe",
        "isipe",
        "हाँ",
        "हां",
        "सही",
        "बिल्कुल",
        "इसी",
        "यही",
        "ठीक",
    )
    if any(m in raw or m in raw_low for m in markers):
        return True
    # Collapsed Latin: haanbilkul… / isipe…
    if any(m.replace(" ", "") in norm for m in ("haan", "yes", "sahi", "bilkul", "isi")):
        return True
    return False


def _is_purpose_statement(user_text: str, norm: str) -> bool:
    """True when the caller is saying why they came (not registration chatter)."""
    if not (user_text or "").strip():
        return False
    if _is_short_ack(norm) or _is_negative(norm) or _is_unsure_requirement(
        user_text, norm
    ):
        return False
    if _is_asr_keyterm_echo(user_text, norm):
        return False
    if _extract_mobile(user_text) and len(norm) < 14:
        return False
    if _extract_email(user_text) and len(norm) < 40:
        return False
    # Name lines were wrongly saved into Scheme/Notes — never treat as purpose.
    if _is_name_introduction(user_text, norm):
        return False
    raw = (user_text or "").lower()
    hint = any(h in raw or h in (user_text or "") for h in _REQUIREMENT_HINTS)
    if hint:
        return True
    # Require a clear requirement hint — length alone is not enough
    # (long name/email corrections were saved as "why they called").
    return False


def _purpose_from_history(history: list[dict[str, str]]) -> str | None:
    """Latest real purpose only — skip name/mobile/email registration turns."""
    found: str | None = None
    for m in history:
        if m.get("role") != "user":
            continue
        text = (m.get("content") or "").strip()
        if not text:
            continue
        norm = _norm_speech(text)
        if _is_purpose_statement(text, norm):
            found = text[:400]
    return found


def _purpose_prompt(*, examples: bool, english: bool) -> str:
    if examples:
        return _PURPOSE_EXAMPLES_EN if english else _PURPOSE_EXAMPLES_HI
    return _PURPOSE_OPEN_EN if english else _PURPOSE_OPEN_HI


def _assistant_asked_for(history: list[dict[str, str]], kind: str) -> bool:
    for m in reversed(history):
        if m.get("role") != "assistant":
            continue
        c = (m.get("content") or "").lower()
        raw = m.get("content") or ""
        if kind == "name" and (
            "naam" in c or "name" in c or "नाम" in raw
        ):
            return True
        if kind == "mobile" and (
            "contact number" in c
            or "mobile" in c
            or "number" in c
            or "नंबर" in raw
            or "number bata" in c
            or "isi number" in c
        ):
            return True
        if kind == "email" and ("email" in c or "ईमेल" in raw):
            return True
        if kind == "confirm" and (
            "confirm" in c or "sahi hain" in c or "details sahi" in c
        ):
            return True
        # Only inspect the latest assistant turn for "what we just asked".
        break
    return False


def _extract_mobile(text: str) -> str | None:
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+{digits}"
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return f"+91{digits[1:]}"
    return None


def _extract_email(text: str) -> str | None:
    m = re.search(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
        text or "",
    )
    return m.group(0).lower() if m else None


_NOT_A_NAME = {
    "haan",
    "han",
    "ha",
    "yes",
    "ok",
    "okay",
    "ji",
    "nahi",
    "no",
    "hello",
    "hi",
    "hey",
    "namaste",
    "namaskar",
    "hindi",
    "english",
    "hinglish",
    "hindi mein",
    "english mein",
    "in hindi",
    "in english",
    "हिंदी",
    "हिन्दी",
    "अंग्रेजी",
    "इंग्लिश",
    "हाँ",
    "हां",
    "जी",
    "ठीक",
    "theek",
    "मेरा",
    "नाम",
    "iid",
    "business",
    "membership",
    "pmegp",
    "help",
    "madad",
    "email",
    "sir",
}

# ASR garbage that must never become a CRM name (logs: "जी तक sir में").
_NAME_JUNK_TOKENS = {
    "sir",
    "madam",
    "ji",
    "haan",
    "han",
    "ha",
    "yes",
    "ok",
    "okay",
    "tak",
    "mein",
    "main",
    "hai",
    "hoon",
    "hu",
    "theek",
    "thik",
    "hello",
    "hi",
    "hey",
    "please",
    "जी",
    "हाँ",
    "हां",
    "तक",
    "में",
    "है",
    "हूँ",
    "हूं",
    "ठीक",
    "सर",
    "मैडम",
}


def _extract_name(text: str) -> str | None:
    raw = (text or "").strip()
    # Strip common prefixes: mera naam X / मेरा नाम X / my name is X
    cleaned = re.sub(
        r"^(mera\s+naam\s+|my\s+name\s+is\s+|i\s+am\s+|myself\s+|naam\s+|"
        r"मेरा\s+नाम\s+|मेरा\s+नाम\s+है\s+|नाम\s+है\s+|नाम\s+)",
        "",
        raw,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(hai|hoon|hu|ji|है|हूँ|हूं|mein|में)\.?$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.strip(" .।,")
    # Drop leftover "मेरा नाम" / "mera naam" if still glued mid-phrase
    cleaned = re.sub(
        r"^(mera\s+naam\s+|मेरा\s+नाम\s+)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip(" .।,")
    if len(cleaned) < 2 or len(cleaned) > 80:
        return None
    if any(ch.isdigit() for ch in cleaned):
        return None
    letters = sum(
        1 for ch in cleaned if ch.isalpha() or ("\u0900" <= ch <= "\u097F")
    )
    if letters < 2:
        return None
    low = cleaned.lower().strip()
    compact = re.sub(r"\s+", " ", low)
    if compact in _NOT_A_NAME or low in _NOT_A_NAME:
        return None
    # Never treat हाँ / जी / Hello as a person name (logs: reg name=हाँ).
    if _is_short_ack(_norm_speech(cleaned)) or _is_greeting_reopen(
        _norm_speech(cleaned)
    ):
        return None
    tokens = compact.split()
    if not tokens or len(tokens) > 4:
        return None
    if any(t in _NAME_JUNK_TOKENS for t in tokens):
        return None
    # Language / meta / email phrases must never become CRM names.
    if re.search(
        r"(hindi|english|hinglish|namaste|membership|pmegp|scheme|email|@|sir)",
        compact,
        flags=re.IGNORECASE,
    ):
        return None
    if _detect_language_choice(cleaned, _norm_speech(cleaned)):
        return None
    return cleaned


def _quick_spoken_reply(
    *,
    user_text: str,
    norm: str,
    user_turns: int,
    history: list[dict[str, str]],
    name_collected: bool = False,
) -> str | None:
    """
    Instant replies for early language choice + mid-call hello (avoid LLM silence).
    """
    if _looks_like_query(user_text, norm):
        return None  # let FAQ path / LLM answer
    # Mid-call Hello/Namaste used to hang on slow LLM → dead air.
    if _is_greeting_reopen(norm):
        if user_turns <= 2 and not name_collected:
            return "Namaste! Bataiye, IID ke baare mein kya jaanna hai?"
        return "Ji, boliye — main sun rahi hoon."

    lang = _detect_language_choice(user_text, norm)
    if user_turns <= 2 and lang in {"hi", "en"}:
        if name_collected:
            return None  # continue normal CRM / LLM flow
        if _assistant_already_asked_name(history):
            # Language choice after name ask → ask mobile, do not re-ask name.
            return (
                "Theek hai. Aapka contact number bataiye?"
                if lang == "hi"
                else "Okay. May I have your contact number?"
            )
        return (
            "Ji, bilkul. Sabse pehle, kya main aapka poora naam jaan sakti hoon?"
            if lang == "hi"
            else "Certainly. May I know your full name, please?"
        )
    return None


def _first_sentence(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    for sep in (".", "!", "?", "।"):
        if sep in raw:
            head, _, _rest = raw.partition(sep)
            return (head + sep).strip()
    return raw


class CascadeSession:
    """
    Phase 2 media plane:
      start  → TTS greeting (chime fallback)
      media  → VAD → ASR → LLM → TTS playAudio (half-duplex)
      close  → mark voice_call completed
    """

    _live: dict[str, "CascadeSession"] = {}

    @classmethod
    def register(cls, session: "CascadeSession") -> None:
        if session.call_uuid:
            cls._live[session.call_uuid] = session
        if session.stream_id:
            cls._live[session.stream_id] = session

    @classmethod
    def unregister(cls, session: "CascadeSession") -> None:
        for key in (session.call_uuid, session.stream_id):
            if key and cls._live.get(key) is session:
                cls._live.pop(key, None)

    @classmethod
    def notify_played(cls, *, call_uuid: str | None, stream_id: str | None) -> None:
        sess = None
        if stream_id:
            sess = cls._live.get(stream_id)
        if sess is None and call_uuid:
            sess = cls._live.get(call_uuid)
        if sess is not None:
            sess._play_done.set()
            logger.info(
                "Cascade playout notified via statusCallback call=%s stream=%s",
                call_uuid,
                stream_id,
            )

    def __init__(
        self,
        websocket: WebSocket,
        *,
        call_uuid: str | None = None,
        voice_call_id: UUID | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.websocket = websocket
        self.call_uuid = (call_uuid or "").strip() or None
        self.voice_call_id = voice_call_id
        self.settings = settings or get_settings()
        self.stream_id: str | None = None
        self.input_sample_rate = 8000
        self.input_encoding = "audio/x-l16"
        self.media_frames = 0
        self.media_bytes = 0
        self._closed = False
        self.echo = bool(getattr(self.settings, "voice_cascade_echo", False))
        self.tenant_id: str | None = None
        self.agent_id: UUID | None = None
        self.enabled_tools: list[str] | None = None
        self.tool_schemas: list[dict[str, Any]] = []
        self.from_e164: str | None = None
        self.to_e164: str | None = None
        self.voice_engine: str = ENGINE_ECONOMY
        self.instructions = (self.settings.ai_instructions or "").strip()
        self.greeting = (
            self.settings.ai_greeting or "Thank you for calling. How can I help you?"
        ).strip()
        self.history: list[dict[str, str]] = []
        # Strict IID flow: FAQ fast-path only after CRM lead save succeeds.
        self._crm_ready: bool = False
        self._purpose_asked: bool = False
        self._purpose_known: bool = False
        self._purpose_examples_given: bool = False
        # Why the caller came — captured even before CRM save.
        self._pending_purpose: str | None = None
        self._reg_name: str | None = None
        self._reg_mobile: str | None = None
        self._reg_email: str | None = None
        self._reg_confirmed: bool = False
        self._lead_id: str | None = None
        self.usage: dict[str, Any] = {
            "asr_turns": 0,
            "asr_audio_sec": 0.0,
            "llm_turns": 0,
            "tts_chars": 0,
            "tool_calls": 0,
        }
        self._started_at = time.monotonic()
        self._max_call_sec = float(
            getattr(self.settings, "voice_cascade_max_sec", 600) or 600
        )
        # Floor end-silence so a too-low .env value cannot fragment speech
        # (logs showed SILENCE_MS=100 → dozens of drop-short → apparent mute).
        end_sil = float(
            getattr(self.settings, "voice_cascade_vad_silence_ms", 520) or 520
        )
        end_sil = max(420.0, min(end_sil, 900.0))
        thr = float(
            getattr(self.settings, "voice_cascade_vad_threshold", 280) or 280
        )
        self.vad = EnergyVad(
            sample_rate=8000,
            silence_threshold=thr,
            end_silence_ms=end_sil,
            min_speech_ms=180.0,
            max_utterance_ms=14_000.0,
            threshold_floor=180.0,
            calibrate_ms=220.0,
            hangover_ms=120.0,
            merge_window_ms=500.0,
            prering_ms=200.0,
        )
        self._last_user_at = 0.0
        self._idle_nudged = False
        self._idle_nudge_task: asyncio.Task[None] | None = None
        # Option A: Sarvam realtime streaming STT (server VAD). Falls back to
        # local EnergyVad + REST ASR if connect fails.
        self._rt_asr: SarvamRealtimeAsr | None = None
        self._rt_asr_enabled = bool(
            getattr(self.settings, "sarvam_asr_realtime", True)
        )
        self._rt_asr_started = False
        self._rt_asr_lock = asyncio.Lock()
        self.call_direction: str = "inbound"
        self._last_rms = 0.0
        self._last_peak = 0
        self._playback_active = False
        # Half-duplex: listen only after greeting + when not in a turn/TTS.
        self._listening = False
        self._listen_at = 0.0
        self._busy = False
        self._play_done = asyncio.Event()
        self._await_checkpoint: str | None = None
        self._barge_loud_ms = 0.0
        self._play_started_at = 0.0
        self._turn_lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()
        self._send_lock = asyncio.Lock()
        self._consecutive_failures = 0

    async def run(self) -> None:
        try:
            while True:
                raw = await self.websocket.receive_text()
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning(
                        "Cascade WS non-JSON frame call_uuid=%s", self.call_uuid
                    )
                    continue
                if not isinstance(data, dict):
                    continue
                event = str(data.get("event") or "")
                if event == "start":
                    await self._on_start(data)
                elif event == "media":
                    await self._on_media(data)
                elif event == "playedStream":
                    # Signal playout finished — do NOT clear _playback_active mid-TTS.
                    name = str(data.get("name") or "").strip() or None
                    if (
                        self._await_checkpoint
                        and name
                        and name == self._await_checkpoint
                    ):
                        self._play_done.set()
                    elif self._await_checkpoint and not name:
                        self._play_done.set()
                    logger.info("Cascade playedStream name=%s", name)
                elif event == "clearedAudio":
                    logger.debug("Cascade clearedAudio ack")
                else:
                    logger.debug("Cascade ignored event=%s", event)
        except Exception as exc:
            if not self._is_ws_gone(exc):
                logger.exception(
                    "Cascade WS error call_uuid=%s stream_id=%s",
                    self.call_uuid,
                    self.stream_id,
                )
            else:
                logger.info(
                    "Cascade WS disconnected (%s) call_uuid=%s",
                    type(exc).__name__,
                    self.call_uuid,
                )
        finally:
            await self.close()

    async def _on_start(self, data: dict[str, Any]) -> None:
        start = data.get("start") if isinstance(data.get("start"), dict) else {}
        self.stream_id = (
            str(data.get("streamId") or start.get("streamId") or "").strip() or None
        )
        if not self.call_uuid:
            self.call_uuid = str(start.get("callId") or "").strip() or None
        media_format = (
            start.get("mediaFormat") if isinstance(start.get("mediaFormat"), dict) else {}
        )
        try:
            self.input_sample_rate = int(media_format.get("sampleRate") or 8000)
        except (TypeError, ValueError):
            self.input_sample_rate = 8000
        self.input_encoding = str(
            media_format.get("encoding") or "audio/x-l16"
        ).strip()
        self.vad.sample_rate = self.input_sample_rate
        self.vad.reset()

        await self._load_call_context()
        logger.info(
            "Cascade start call_uuid=%s stream_id=%s format=%s/%s vcid=%s tenant=%s engine=%s",
            self.call_uuid,
            self.stream_id,
            self.input_encoding,
            self.input_sample_rate,
            self.voice_call_id,
            self.tenant_id,
            self.voice_engine,
        )
        # Stamp meta in background; greeting must start immediately (inbound hangups).
        self._spawn(self._stamp_stream_meta())
        self.register(self)
        # Start Sarvam realtime ASR during greeting so it is ready when we listen.
        self._spawn(self._ensure_realtime_asr())
        self._spawn(self._speak_greeting())

    async def _load_call_context(self) -> None:
        if self.voice_call_id is None:
            return
        try:
            async with AsyncSessionLocal() as session:
                call = await session.get(VoiceCall, self.voice_call_id)
                if call is None:
                    return
                self.tenant_id = call.tenant_id
                self.from_e164 = call.from_e164
                self.to_e164 = call.to_e164
                self.call_direction = (call.direction or "inbound").strip().lower()
                meta0 = call.metadata_json if isinstance(call.metadata_json, dict) else {}
                self.voice_engine = normalize_voice_engine(
                    meta0.get("voice_engine") or ENGINE_ECONOMY
                )
                # Defaults from settings (.env AI_*), then tenant, then agent studio.
                self.instructions = (self.settings.ai_instructions or "").strip() or self.instructions
                self.greeting = (self.settings.ai_greeting or "").strip() or self.greeting
                tenant = await session.get(Tenant, call.tenant_id)
                if tenant is not None:
                    if not meta0.get("voice_engine") and getattr(
                        tenant, "voice_engine", None
                    ):
                        self.voice_engine = normalize_voice_engine(tenant.voice_engine)
                    if tenant.system_prompt:
                        self.instructions = tenant.system_prompt.strip()
                    if tenant.greeting:
                        self.greeting = tenant.greeting.strip()
                try:
                    from app.agents.studio import resolve_voice_agent
                    from app.voice.accept import _resolve_agent_prompts

                    instr, greet, agent_voice, tools = await _resolve_agent_prompts(
                        call.tenant_id,
                        fallback_instructions=self.instructions,
                        fallback_greeting=self.greeting,
                    )
                    if instr:
                        self.instructions = instr
                    if greet:
                        self.greeting = greet
                    if agent_voice:
                        self.settings = self.settings.model_copy(
                            update={"openai_voice": agent_voice}
                        )
                    if tools:
                        self.enabled_tools = list(tools)
                    else:
                        self.enabled_tools = None
                    agent, _ver, _tn = await resolve_voice_agent(
                        session, call.tenant_id
                    )
                    if agent is not None:
                        self.agent_id = agent.id
                    self.tool_schemas = await filter_active_tool_schemas(
                        self.enabled_tools, session
                    )
                    from app.agents.receptionist_prompt import (
                        RECEPTIONIST_INSTRUCTIONS,
                    )

                    # Source of truth: receptionist_prompt.py (§5→§7 RAG rules).
                    instr = (self.instructions or "").strip()
                    if (
                        "STRICT KNOWLEDGE BASE" not in instr
                        or "SECTION NAMES ONLY" not in instr
                    ):
                        self.instructions = RECEPTIONIST_INSTRUCTIONS
                        logger.info(
                            "Cascade instructions forced from receptionist_prompt.py"
                        )
                    using_official = (self.instructions or "").lstrip().startswith(
                        "# IID AI VOICE AGENT"
                    ) or (self.instructions or "").strip() == RECEPTIONIST_INSTRUCTIONS.strip()
                    logger.info(
                        "Cascade tools loaded n=%s names=%s prompt_official_iid=%s prompt_chars=%s",
                        len(self.tool_schemas),
                        [t.get("name") for t in self.tool_schemas],
                        using_official,
                        len(self.instructions or ""),
                    )
                except Exception:
                    logger.exception("Cascade agent prompt resolve failed")

                # Outbound: person on the phone is To; inbound: From.
                party = (
                    self.to_e164
                    if self.call_direction == "outbound"
                    else self.from_e164
                )
                try:
                    from app.voice.accept import _with_caller_context

                    enriched = await _with_caller_context(
                        call.tenant_id, party, self.instructions
                    )
                    if enriched:
                        self.instructions = enriched
                except Exception:
                    logger.exception("Cascade caller context failed")
                if party:
                    self.instructions = (
                        f"{self.instructions}\n\n"
                        f"CALLER_MOBILE={party} "
                        f"(use this for lookup_caller when mobile omitted)."
                    ).strip()
                logger.info(
                    "Cascade prompts ready chars=%s greeting_chars=%s dir=%s party=%s",
                    len(self.instructions or ""),
                    len(self.greeting or ""),
                    self.call_direction,
                    party,
                )
        except Exception:
            logger.exception("Cascade load context failed vcid=%s", self.voice_call_id)

    async def _stamp_stream_meta(self) -> None:
        if self.voice_call_id is None:
            return
        try:
            async with AsyncSessionLocal() as session:
                call = await session.get(VoiceCall, self.voice_call_id)
                if call is None:
                    return
                meta = dict(call.metadata_json or {})
                meta["openai_api"] = "cascade"
                meta["voice_engine"] = self.voice_engine or meta.get("voice_engine") or "economy"
                meta["cascade_phase"] = 2
                if self.voice_engine in {"economy_a", "economy_b"}:
                    meta["cascade_asr_model"] = (
                        getattr(self.settings, "sarvam_asr_model", None)
                        or getattr(self.settings, "voxtral_asr_model", None)
                    )
                    meta["cascade_tts_model"] = (
                        getattr(self.settings, "sarvam_tts_model", None)
                        or getattr(self.settings, "voxtral_tts_model", None)
                    )
                    meta["cascade_llm_model"] = (
                        getattr(self.settings, "sarvam_llm_model", None)
                        if self.voice_engine == "economy_a"
                        else getattr(self.settings, "deepseek_model", None)
                    )
                    meta["cascade_provider_stack"] = self.voice_engine
                else:
                    meta["cascade_asr_model"] = getattr(
                        self.settings, "openai_cascade_asr_model", None
                    )
                    meta["cascade_tts_model"] = getattr(
                        self.settings, "openai_cascade_tts_model", None
                    )
                    meta["cascade_llm_model"] = self.settings.openai_responses_model
                if self.stream_id:
                    meta["vobiz_stream_id"] = self.stream_id
                if self.call_uuid:
                    meta["vobiz_call_uuid"] = self.call_uuid
                meta["cascade_media_format"] = {
                    "encoding": self.input_encoding,
                    "sampleRate": self.input_sample_rate,
                }
                call.metadata_json = meta
                flag_modified(call, "metadata_json")
                await session.commit()
        except Exception:
            logger.exception(
                "Cascade failed to stamp stream meta vcid=%s", self.voice_call_id
            )

    def _tts_allowed(self) -> bool:
        if self.echo:
            return False
        if self.voice_engine in {ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}:
            return True
        return bool((self.settings.openai_api_key or "").strip())

    async def _speak_greeting(self) -> None:
        text = (self.greeting or "").strip()
        # MUST keep full greeting (incl. Hindi/English question). first_sentence
        # clamp previously cut after "…bol rahi hoon." → 45s of dead air.
        spoken = (
            clamp_spoken(text, max_words=55, first_sentence=False)
            or text
            or _first_sentence(text)
        )
        if spoken and self._tts_allowed():
            try:
                logger.info(
                    "Cascade greeting TTS starting chars=%s (full=%s) engine=%s",
                    len(spoken),
                    len(text),
                    self.voice_engine,
                )
                # Stream Bulbul chunks to Vobiz immediately (~0.8s first audio).
                # Do NOT wait for full PCM — full greeting synth is ~4s and
                # inbound callers hang up before hearing anything.
                await self._speak_text(spoken, clamp=False)
                self.history.append({"role": "assistant", "content": text or spoken})
                self._spawn(self._persist_role("assistant", text or spoken))
            except Exception:
                logger.exception("Cascade TTS greeting failed")
                try:
                    await self._play_chime()
                except Exception:
                    logger.exception("Cascade chime fallback failed")
        else:
            try:
                await self._play_chime()
            except Exception:
                logger.exception("Cascade chime failed")
        if not self._listening and not self._closed:
            self._arm_listening("greeting done")
        else:
            logger.info("Cascade greeting done")
        if not self._closed:
            self._spawn(self._idle_language_reprompt())

    async def _idle_language_reprompt(self) -> None:
        """If caller stays silent after greeting, ask language again once."""
        try:
            await asyncio.sleep(6.0)
        except asyncio.CancelledError:
            return
        if self._closed or self._busy or not self._listening:
            return
        if any(m.get("role") == "user" for m in self.history):
            return
        prompt = "Ji, Hindi mein baat karein ya English mein?"
        logger.info("Cascade idle language re-prompt")
        self._busy = True
        self._listening = False
        try:
            await self._speak_text(prompt, clamp=False)
            self.history.append({"role": "assistant", "content": prompt})
            self._spawn(self._persist_role("assistant", prompt))
        except Exception:
            logger.exception("Cascade idle re-prompt failed")
        finally:
            self._busy = False
            if not self._closed:
                self._arm_listening("after idle re-prompt")

    async def _play_chime(self) -> None:
        if not self.stream_id:
            return
        rate = 8000
        pcm = generate_phase1_greeting_pcm(sample_rate=rate)
        await self._play_pcm(
            pcm, sample_rate=rate, checkpoint="phase2-chime", arm_barge_in=False
        )

    async def _on_media(self, data: dict[str, Any]) -> None:
        media = data.get("media") if isinstance(data.get("media"), dict) else {}
        payload = media.get("payload")
        if not payload:
            return
        try:
            raw = base64.b64decode(payload)
        except Exception:
            return
        self.media_frames += 1
        self.media_bytes += len(raw)

        enc = self.input_encoding.lower()
        if "mulaw" in enc or "ulaw" in enc:
            pcm = ulaw_to_pcm16(raw)
        else:
            pcm = raw

        if self.echo:
            if self.stream_id and "mulaw" not in enc and "ulaw" not in enc:
                await self._send_json(
                    play_audio_event(
                        stream_id=self.stream_id,
                        pcm_chunk=raw,
                        sample_rate=self.input_sample_rate,
                    )
                )
            return

        if (
            self._max_call_sec > 0
            and (time.monotonic() - self._started_at) >= self._max_call_sec
        ):
            logger.info("Cascade max call duration reached — closing")
            await self.close()
            try:
                await self.websocket.close()
            except Exception:
                pass
            return

        # Soft barge-in: after ~1.4s of agent speech, sustained loud caller
        # energy interrupts TTS so IID monologues don't ignore the next query.
        # (Full barge from t=0 caused echo wipe; delayed threshold is safer.)
        if self._playback_active and not self._busy:
            started = float(self._play_started_at or 0.0)
            played = (time.monotonic() - started) if started else 0.0
            if played >= 1.4:
                rms = float(pcm16_rms(pcm) or 0.0)
                thr = float(
                    getattr(self.settings, "voice_cascade_vad_threshold", 280) or 280
                ) * 2.2
                if rms >= thr:
                    self._barge_loud_ms += 20.0
                else:
                    self._barge_loud_ms = max(0.0, self._barge_loud_ms - 50.0)
                if self._barge_loud_ms >= 320.0:
                    logger.info(
                        "Cascade soft barge-in rms=%.1f thr=%.1f played=%.1fs",
                        rms,
                        thr,
                        played,
                    )
                    self._barge_loud_ms = 0.0
                    await self._barge_in()
            else:
                self._barge_loud_ms = 0.0

        # Half-duplex: never ASR while greeting/TTS/turn is running.
        if self._playback_active or self._busy or not self._listening:
            if self.media_frames == 1 or self.media_frames % 250 == 0:
                logger.info(
                    "Cascade media frames=%s bytes=%s listening=%s busy=%s play=%s rt=%s",
                    self.media_frames,
                    self.media_bytes,
                    self._listening,
                    self._busy,
                    self._playback_active,
                    bool(self._rt_asr and self._rt_asr.ready),
                )
            return

        # Echo guard after TTS arm — PSTN tail / line echo otherwise becomes
        # fake ASR turns (logs: हाँ। right after premature arm).
        if time.monotonic() - self._listen_at < 0.35:
            return

        # Option A: stream PCM to Sarvam realtime STT (server VAD).
        if self._rt_asr and self._rt_asr.ready:
            self._rt_asr.push_pcm(pcm)
            if self.media_frames == 1 or self.media_frames % 250 == 0:
                logger.info(
                    "Cascade media frames=%s bytes=%s listening=True realtime_asr=True",
                    self.media_frames,
                    self.media_bytes,
                )
            return

        # Fallback: local energy VAD → REST ASR.
        utterance, rms, peak = self.vad.push(pcm)
        self._last_rms = rms
        self._last_peak = peak
        if utterance:
            self._spawn(self._handle_utterance(utterance))

        if self.media_frames == 1 or self.media_frames % 250 == 0:
            logger.info(
                "Cascade media frames=%s bytes=%s listening=True rms=%.1f peak=%s thr=%.1f active=%s",
                self.media_frames,
                self.media_bytes,
                rms,
                peak,
                self.vad.threshold,
                self.vad.is_speech_active,
            )

    def _economy_engine(self) -> bool:
        return (self.voice_engine or "").strip().lower() in {
            "economy_a",
            "economy_b",
        }

    async def _ensure_realtime_asr(self) -> None:
        if not self._rt_asr_enabled or not self._economy_engine():
            return
        if self._rt_asr and self._rt_asr.ready:
            return
        # Single-flight: greeting + arm_listening both spawn this; a second
        # connect was timing out and wiping the live socket (REST fallback).
        async with self._rt_asr_lock:
            if self._rt_asr and self._rt_asr.ready:
                return
            if self._rt_asr is not None and self._rt_asr_started:
                # Client exists; internal reconnect handles drops.
                return
            self._rt_asr_started = True
            rt = SarvamRealtimeAsr(
                self.settings,
                on_final=self._on_realtime_final,
                sample_rate=self.input_sample_rate or 8000,
            )
            ok = await rt.start()
            if ok:
                self._rt_asr = rt
                listening_now = (
                    self._listening and not self._busy and not self._playback_active
                )
                rt.set_listening(listening_now)
                logger.info(
                    "Cascade using Sarvam realtime ASR (server VAD) listening=%s",
                    listening_now,
                )
            else:
                await rt.stop()
                logger.warning(
                    "Cascade realtime ASR unavailable — falling back to local VAD + REST"
                )
                self._rt_asr = None
                # Allow a later retry from _arm_listening.
                self._rt_asr_started = False

    async def _on_realtime_final(self, text: str) -> None:
        """Sarvam server-VAD completed a user turn."""
        async with self._turn_lock:
            if self._closed or self._busy:
                return
            eng = (self.voice_engine or "").strip().lower()
            if eng not in {"economy_a", "economy_b"} and not (
                self.settings.openai_api_key or ""
            ).strip():
                return
            self._busy = True
            self._listening = False
            if self._rt_asr:
                self._rt_asr.set_listening(False)
            self.vad.reset()
            try:
                self.usage["asr_turns"] = int(self.usage.get("asr_turns") or 0) + 1
                await self._consume_user_text(text)
            finally:
                self._busy = False
                if not self._closed:
                    self._arm_listening("realtime turn done")

    async def _handle_utterance(self, pcm: bytes) -> None:
        async with self._turn_lock:
            if self._closed:
                return
            # OpenAI key only required for OpenAI Economy; A/B use Sarvam (+ DeepSeek).
            eng = (self.voice_engine or "").strip().lower()
            if eng not in {"economy_a", "economy_b"} and not (
                self.settings.openai_api_key or ""
            ).strip():
                return
            self._busy = True
            self._listening = False
            if self._rt_asr:
                self._rt_asr.set_listening(False)
            self.vad.reset()
            try:
                # Drop clicks / echo stubs; keep short "Haan"/"Yes" (~200ms+)
                if len(pcm) < int(self.input_sample_rate * 0.20) * 2:
                    logger.info("Cascade skip short utterance bytes=%s", len(pcm))
                    return
                try:
                    logger.info(
                        "Cascade ASR start bytes=%s engine=%s",
                        len(pcm),
                        self.voice_engine,
                    )
                    user_text = await asyncio.wait_for(
                        transcribe_for_engine(
                            self.settings,
                            self.voice_engine,
                            pcm,
                            sample_rate=self.input_sample_rate,
                        ),
                        timeout=12.0,
                    )
                    self.usage["asr_turns"] = int(self.usage.get("asr_turns") or 0) + 1
                    asr_sec = len(pcm) / float(max(1, self.input_sample_rate) * 2)
                    self.usage["asr_audio_sec"] = round(
                        float(self.usage.get("asr_audio_sec") or 0) + asr_sec, 3
                    )
                except asyncio.TimeoutError:
                    logger.error("Cascade ASR timeout — re-arming listen")
                    self._consecutive_failures += 1
                    try:
                        await self._speak_text(
                            "Ji, network slow hai. Phir se boliye?", clamp=False
                        )
                    except Exception:
                        logger.exception("Cascade ASR timeout prompt failed")
                    await self._maybe_fail_soft()
                    return
                except Exception:
                    logger.exception("Cascade ASR error")
                    self._consecutive_failures += 1
                    try:
                        await self._speak_text(
                            "Ji, sunayi nahi diya. Phir se boliye?", clamp=False
                        )
                    except Exception:
                        logger.exception("Cascade ASR error prompt failed")
                    await self._maybe_fail_soft()
                    return
                await self._consume_user_text(user_text or "")
            finally:
                self._busy = False
                if not self._closed:
                    self._arm_listening("turn done")

    async def _run_registered_tool(
        self, name: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        if not self.tenant_id:
            return {"ok": False, "error": "missing tenant"}
        self.usage["tool_calls"] = int(self.usage.get("tool_calls") or 0) + 1
        if name == "lookup_caller" and not (args.get("mobile") or "").strip():
            party = (
                self.to_e164
                if self.call_direction == "outbound"
                else self.from_e164
            )
            if party:
                args = {**args, "mobile": party}
        enabled = set(self.enabled_tools) if self.enabled_tools is not None else None
        result = await execute_registered_tool(
            settings=self.settings,
            tenant_id=self.tenant_id,
            tool_name=name,
            arguments=args,
            enabled_tools=enabled,
            agent_id=self.agent_id,
            voice_call_id=self.voice_call_id,
            call_context={
                "provider_call_id": self.call_uuid,
                "call_row_id": self.voice_call_id,
                "from_e164": self.from_e164,
                "to_e164": self.to_e164,
            },
        )
        if name == "create_lead" and isinstance(result, dict) and result.get("ok"):
            self._crm_ready = True
            lid = result.get("lead_id") or result.get("id")
            if lid:
                self._lead_id = str(lid)
            logger.info(
                "Cascade create_lead ok lead_id=%s contact=%s",
                self._lead_id,
                result.get("contact_id"),
            )
        if name == "update_lead" and isinstance(result, dict) and result.get("ok"):
            self._purpose_known = True
        return result if isinstance(result, dict) else {"ok": False}

    def _remember_purpose(self, user_text: str) -> str | None:
        """Keep the caller's reason for calling (pre- or post-CRM)."""
        text = (user_text or "").strip()
        norm = _norm_speech(text)
        if not _is_purpose_statement(text, norm):
            return None
        self._pending_purpose = text[:400]
        logger.info("Cascade purpose remembered: %s", self._pending_purpose[:80])
        return self._pending_purpose

    async def _persist_requirement(self, user_text: str) -> bool:
        """
        Deterministic update_lead for stated purpose/requirement.
        Saves why the customer came onto the lead (purpose + notes).
        """
        text = (self._remember_purpose(user_text) or "").strip()[:400]
        if len(text) < 3:
            # Do not fall back to raw user_text — that saved names into Scheme.
            return False
        if not self.tenant_id or not self._crm_ready:
            # Pre-CRM: kept on _pending_purpose until create_lead.
            return False
        args: dict[str, Any] = {
            "purpose": text[:240],
            "scheme_details": text[:240],
            "notes": f"Why they called: {text[:400]}",
        }
        if self._lead_id:
            args["lead_id"] = self._lead_id
        prev_tools = self.enabled_tools
        if self.enabled_tools is not None and "update_lead" not in self.enabled_tools:
            self.enabled_tools = list(self.enabled_tools) + ["update_lead"]
        try:
            result = await self._run_registered_tool("update_lead", args)
        finally:
            self.enabled_tools = prev_tools
        if result.get("ok"):
            self._purpose_known = True
            logger.info(
                "Cascade update_lead purpose ok lead_id=%s text=%s",
                self._lead_id or result.get("lead_id"),
                text[:80],
            )
            return True
        # Avoid re-asking purpose forever if CRM patch failed once.
        self._purpose_known = True
        logger.warning(
            "Cascade update_lead purpose failed: %s",
            result.get("error"),
        )
        return False

    async def _maybe_auto_save_lead(
        self, user_text: str, norm: str
    ) -> str | None:
        """
        Deterministic CRM save — do not rely on the LLM calling create_lead.
        FAQ/quick paths were skipping tools, so leads never saved.
        Returns a spoken line if we just saved (caller should speak it and return).
        """
        if self._crm_ready or not self.tenant_id:
            return None

        asked_name = _assistant_asked_for(self.history[:-1], "name")
        asked_mobile = _assistant_asked_for(self.history[:-1], "mobile")
        asked_email = _assistant_asked_for(self.history[:-1], "email")
        asked_confirm = _assistant_asked_for(self.history[:-1], "confirm")

        # Collect name whenever assistant asked, or a clear short name utterance.
        name_just_set = False
        name = _extract_name(user_text)
        if name and (
            asked_name
            or (not self._reg_name and len(name.split()) <= 4 and not _extract_mobile(user_text))
        ):
            self._reg_name = name
            name_just_set = True
            logger.info("Cascade reg name=%s", name)

        got_mobile_this_turn = False
        mobile = _extract_mobile(user_text)
        if mobile:
            self._reg_mobile = mobile
            got_mobile_this_turn = True
            logger.info("Cascade reg mobile=%s", mobile)
        elif asked_mobile and _confirms_cli_number(user_text, norm):
            # Confirm CLI / party number (हाँ बिल्कुल सही इसी पे …)
            party = (
                self.to_e164
                if self.call_direction == "outbound"
                else self.from_e164
            )
            if party:
                self._reg_mobile = (
                    party if party.startswith("+") else f"+{party.lstrip('+')}"
                )
                got_mobile_this_turn = True
                logger.info("Cascade reg mobile from CLI=%s", self._reg_mobile)

        email = _extract_email(user_text)
        if email:
            self._reg_email = email
            logger.info("Cascade reg email=%s", email)
        elif asked_email and (
            _is_negative(norm)
            or "nahi" in norm
            or "no email" in (user_text or "").lower()
            or "skip" in norm
        ):
            self._reg_email = None  # explicit skip
            self._reg_confirmed = True

        if asked_confirm and (
            _is_short_ack(norm) or "sahi" in norm or "correct" in norm
        ):
            self._reg_confirmed = True

        # Need name + mobile. After name → ask CLI confirm (never LLM silence).
        if not (self._reg_name and self._reg_mobile):
            if name_just_set and self._reg_name and not self._reg_mobile:
                party = (
                    self.to_e164
                    if self.call_direction == "outbound"
                    else self.from_e164
                )
                digits = "".join(ch for ch in (party or "") if ch.isdigit())
                if len(digits) >= 10:
                    return (
                        f"Dhanyavaad {self._reg_name} ji. "
                        f"Kya main isi number {digits[-10:]} par contact kar sakti hoon?"
                    )
                return (
                    f"Dhanyavaad {self._reg_name} ji. "
                    f"Aapka contact number bataiye?"
                )
            return None

        # Save once we have both, or as soon as email/confirm step is underway /
        # caller moved on to a question (so FAQ never blocks CRM forever).
        should_save = (
            self._reg_confirmed
            or email is not None
            or asked_email
            or asked_confirm
            or got_mobile_this_turn
            or _looks_like_query(user_text, norm)
            or _looks_like_requirement(user_text, norm)
        )
        if not should_save:
            return None

        # Why they called — never use name/mobile/email lines as scheme/notes.
        purpose = self._pending_purpose or _purpose_from_history(self.history)
        if purpose and (
            _is_name_introduction(purpose, _norm_speech(purpose))
            or not _is_purpose_statement(purpose, _norm_speech(purpose))
        ):
            purpose = None
            self._pending_purpose = None
        if purpose:
            self._pending_purpose = purpose
        args: dict[str, Any] = {
            "full_name": self._reg_name,
            "mobile": self._reg_mobile,
            "notes": (
                f"Voice / IID AI Agent. Why they called: {purpose}"
                if purpose
                else "Voice / IID AI Agent"
            ),
        }
        # scheme_details only for real purpose — not registration chatter.
        if purpose:
            args["purpose"] = purpose[:240]
            args["scheme_details"] = purpose[:240]
        if self._reg_email:
            args["email"] = self._reg_email

        # Deterministic path must always be allowed to save.
        prev_tools = self.enabled_tools
        if self.enabled_tools is not None and "create_lead" not in self.enabled_tools:
            self.enabled_tools = list(self.enabled_tools) + ["create_lead"]
        try:
            result = await self._run_registered_tool("create_lead", args)
        finally:
            self.enabled_tools = prev_tools

        if result.get("ok"):
            saved_name = self._reg_name or "ji"
            if purpose:
                self._purpose_known = True
                self._purpose_asked = True
                short = purpose if len(purpose) <= 90 else purpose[:87] + "…"
                return (
                    f"Thank you, {saved_name} ji! Aapki details save ho gayi hain. "
                    f"Aapne bataya — {short}. Main isme aapki madad karti hoon. "
                    f"Aur aap kya jaanna chahenge?"
                )
            return (
                f"Thank you, {saved_name} ji! Aapki details hamare system mein "
                f"successfully save ho gayi hain. Ab mujhe batayein, aap IID ke "
                f"through kis tarah ki assistance chahte hain?"
            )
        logger.warning("Cascade auto create_lead failed: %s", result.get("error"))
        return None

    async def _consume_user_text(self, user_text: str) -> None:
        """Shared turn body after ASR (REST or realtime). Caller holds turn lock."""
        user_text = (user_text or "").strip()
        if not user_text:
            logger.info("Cascade ASR empty — nudge")
            try:
                await self._speak_text(
                    "Ji, boliye — main sun rahi hoon.", clamp=False
                )
            except Exception:
                logger.exception("Cascade ASR empty prompt failed")
            return
        # Allow single-word answers (Hindi / Yes / Haan / Ji).
        # Digit-only mobile numbers are valid — do NOT treat as junk
        # (logs: "6307363671" → "Ji, boliye" loop).
        alpha = sum(
            1
            for ch in user_text
            if ch.isalpha() or ("\u0900" <= ch <= "\u097F")
        )
        if alpha < 1:
            if _extract_mobile(user_text):
                logger.info("Cascade digit-only mobile accepted: %s", user_text[:20])
            else:
                logger.info("Cascade ASR junk ignored: %s", user_text[:80])
                try:
                    await self._speak_text(
                        "Ji, boliye — main sun rahi hoon.", clamp=False
                    )
                except Exception:
                    logger.exception("Cascade ASR junk prompt failed")
                return
        # Drop pure filler / echo stubs (common when listen arms early).
        norm = _norm_speech(user_text)
        filler = {
            "mhm",
            "mm",
            "mmm",
            "hmm",
            "hm",
            "uh",
            "um",
            "uhhuh",
            "ah",
            "oh",
        }
        if norm in filler:
            logger.info("Cascade ASR filler ignored: %s", user_text[:80])
            return
        if _is_asr_keyterm_echo(user_text, norm):
            logger.info("Cascade ASR keyterm echo ignored: %s", user_text[:80])
            try:
                await self._speak_text(
                    "Ji, boliye — aap kya jaanna chahte hain?", clamp=False
                )
            except Exception:
                logger.exception("Cascade TTS keyterm-echo prompt failed")
            return
        logger.info("Cascade user: %s", user_text[:160])
        self._last_user_at = time.monotonic()
        self._idle_nudged = False
        self.history.append({"role": "user", "content": user_text})
        self._spawn(self._persist_role("user", user_text))

        # Drop bogus CRM names like "Hindi mein" from earlier turns.
        if self._reg_name and _extract_name(self._reg_name) is None:
            logger.info("Cascade clearing invalid reg name=%s", self._reg_name)
            self._reg_name = None

        # Remember why they called as soon as they say it (even pre-CRM).
        self._remember_purpose(user_text)

        # Deterministic lead save (does not depend on LLM tool calling).
        saved_line = await self._maybe_auto_save_lead(user_text, norm)
        if saved_line:
            if not self._purpose_known:
                self._purpose_asked = True
            self.history.append({"role": "assistant", "content": saved_line})
            self._spawn(self._persist_role("assistant", saved_line))
            try:
                await self._speak_text(saved_line, clamp=False)
            except Exception:
                logger.exception("Cascade TTS lead-save failed")
            return

        async def _run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
            return await self._run_registered_tool(name, args)

        user_turns = sum(1 for m in self.history if m.get("role") == "user")
        is_query = _looks_like_query(user_text, norm)
        quick = _quick_spoken_reply(
            user_text=user_text,
            norm=norm,
            user_turns=user_turns,
            history=self.history,
            name_collected=bool(self._reg_name),
        )
        if quick:
            logger.info("Cascade quick reply (skip LLM): %s", quick[:80])
            reply = clamp_spoken(quick, max_words=18, first_sentence=False)
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS reply failed")
            return

        english = _history_prefers_english(self.history)
        short_ack = _is_short_ack(norm)
        negative = _is_negative(norm)
        unsure = _is_unsure_requirement(user_text, norm)
        raw_low = (user_text or "").lower()
        # Caller didn't understand last reply — short clear restate, no LLM mush.
        if any(
            x in raw_low or x in (user_text or "")
            for x in (
                "samajh nahi",
                "samajh mein nahi",
                "समझ में नहीं",
                "समझ नहीं",
                "kya bola",
                "क्या बोला",
                "phir se",
                "repeat",
                "clear nahi",
            )
        ):
            reply = (
                "Maaf kijiye. Short mein: IID business guidance, project report "
                "aur training mein madad karti hai. Aap kya jaanna chahte hain?"
            )
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS clarify failed")
            return
        hint_req = any(
            h in raw_low or h in (user_text or "") for h in _REQUIREMENT_HINTS
        )
        looks_req = (
            _looks_like_requirement(user_text, norm)
            and not unsure
            and not short_ack
            and not negative
        )

        # Prompt order (§4→§5→§7): purpose first, then KB only on factual questions.
        want_kb = _is_factual_kb_question(user_text, norm) or (
            is_query and ("?" in (user_text or "") or any(
                h in raw_low for h in ("kya hai", "kitna", "fees", "price", "क्या है", "कितना", "services", "service")
            ))
        )

        # Caller correcting their email — update CRM, never dump IID contact FAQ.
        email_fix = _extract_email(user_text)
        if (
            email_fix
            and self._crm_ready
            and (
                "email" in raw_low
                or "ईमेल" in (user_text or "")
                or "update" in raw_low
                or "change" in raw_low
            )
        ):
            prev = self.enabled_tools
            if self.enabled_tools is not None and "update_lead" not in self.enabled_tools:
                self.enabled_tools = list(self.enabled_tools) + ["update_lead"]
            try:
                args_e: dict[str, Any] = {"email": email_fix}
                if self._lead_id:
                    args_e["lead_id"] = self._lead_id
                await self._run_registered_tool("update_lead", args_e)
            finally:
                self.enabled_tools = prev
            self._reg_email = email_fix
            reply = (
                f"Theek hai, email {email_fix} update ho gaya. Aur kuch?"
                if not english
                else f"Okay, email updated to {email_fix}. Anything else?"
            )
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS email update failed")
            return

        # Pre-CRM: keep registration moving with INSTANT lines (no 8s LLM silence).
        if not self._crm_ready:
            # Name was asked but ASR garbage / unclear — re-ask, never LLM.
            if (
                _assistant_asked_for(self.history[:-1], "name")
                and not self._reg_name
                and not _extract_mobile(user_text)
                and not want_kb
                and not short_ack
                and not negative
            ):
                reply = (
                    "Maaf kijiye, naam clear nahi suna. "
                    "Aapka poora naam phir se boliye?"
                )
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS name re-ask failed")
                return
            # Caller just dictated a mobile — confirm and ask the next field.
            if _extract_mobile(user_text) and self._reg_mobile:
                if not self._reg_name:
                    reply = (
                        f"Theek hai, number {self._reg_mobile[-10:]} mil gaya. "
                        f"Aapka poora naam bataiye?"
                    )
                else:
                    reply = (
                        f"Theek hai, number save ho gaya. "
                        f"Aapka email bataiye, ya skip bol sakte hain."
                    )
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS mobile ack failed")
                return
            if short_ack and not want_kb and not negative:
                if not self._reg_name:
                    reply = "Ji. Aapka poora naam bataiye?"
                elif not self._reg_mobile:
                    reply = "Ji. Aapka contact number bataiye?"
                else:
                    reply = "Ji. Aapka email bataiye, ya skip bol sakte hain."
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS pre-CRM ack failed")
                return
            if _is_purpose_statement(user_text, norm) and not want_kb:
                self._remember_purpose(user_text)
                if not self._reg_name:
                    reply = (
                        "Ji, bilkul. Main help karti hoon. "
                        "Sabse pehle, aapka poora naam bataiye?"
                    )
                elif not self._reg_mobile:
                    reply = "Ji, bilkul. Aapka contact number bataiye?"
                else:
                    reply = "Ji, bilkul. Aapka email bhi mil sakta hai?"
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS pre-CRM purpose failed")
                return
            if want_kb and self.tenant_id:
                kb = await self._answer_from_kb(user_text)
                kb = (
                    clamp_spoken(kb or "", max_words=18, first_sentence=True)
                    or "IID business guidance, project report aur training mein madad karti hai."
                )
                if not self._reg_name:
                    reply = (
                        f"{kb.rstrip('.।')}. Sabse pehle, aapka poora naam bataiye?"
                    )
                elif not self._reg_mobile:
                    reply = f"{kb.rstrip('.।')}. Aapka contact number bataiye?"
                else:
                    reply = (
                        f"{kb.rstrip('.।')}. Aur aap kya jaanna chahenge?"
                    )
                logger.info("Cascade pre-CRM fast KB+reg chars=%s", len(reply))
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS pre-CRM KB failed")
                return

        # Pending purpose from pre-CRM → persist once CRM is ready (don't re-ask).
        if (
            self._crm_ready
            and not self._purpose_known
            and self._pending_purpose
            and not short_ack
        ):
            await self._persist_requirement(self._pending_purpose)

        if self._crm_ready and not self._purpose_known:
            # Already have a remembered purpose — confirm it, don't dump examples.
            if self._pending_purpose and short_ack and not negative:
                saved = await self._persist_requirement(self._pending_purpose)
                short = (self._pending_purpose or "").strip()
                if len(short) > 90:
                    short = short[:87] + "…"
                reply = (
                    f"Ji, bilkul — {short}. Main isme aapki madad karti hoon. "
                    f"Aur aap kya jaanna chahenge?"
                    if not english
                    else (
                        f"Certainly — noted: {short}. How else can I help?"
                    )
                )
                if saved or self._purpose_known:
                    self._purpose_known = True
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS pending-purpose ack failed")
                return
            if unsure or (
                short_ack
                and self._purpose_asked
                and not self._purpose_examples_given
                and not self._pending_purpose
            ):
                reply = _purpose_prompt(examples=True, english=english)
                self._purpose_asked = True
                self._purpose_examples_given = True
                logger.info("Cascade purpose examples (caller unsure)")
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS purpose examples failed")
                return
            if short_ack and not negative and not want_kb and not self._pending_purpose:
                reply = _purpose_prompt(examples=False, english=english)
                self._purpose_asked = True
                logger.info("Cascade purpose open question")
                self.history.append({"role": "assistant", "content": reply})
                self._spawn(self._persist_role("assistant", reply))
                try:
                    await self._speak_text(reply, clamp=False)
                except Exception:
                    logger.exception("Cascade TTS purpose open failed")
                return
            if (
                _is_purpose_statement(user_text, norm)
                or (
                    self._purpose_asked
                    and not unsure
                    and not short_ack
                    and not negative
                    and not _is_name_introduction(user_text, norm)
                    and len(norm) >= 8
                    and hint_req
                )
            ):
                saved = await self._persist_requirement(user_text)
                # Acknowledge only real purpose — never name/email registration lines.
                if saved and not want_kb:
                    short = (user_text or "").strip()
                    if len(short) > 90:
                        short = short[:87] + "…"
                    reply = (
                        f"Ji, bilkul — {short}. Main isme aapki madad karti hoon. "
                        f"Kya iske baare mein aur details chahiye?"
                        if not english
                        else (
                            f"Certainly — noted: {short}. I can help with that. "
                            f"Would you like more details?"
                        )
                    )
                    reply = clamp_spoken(reply, max_words=36, first_sentence=False)
                    self.history.append({"role": "assistant", "content": reply})
                    self._spawn(self._persist_role("assistant", reply))
                    try:
                        await self._speak_text(reply, clamp=False)
                    except Exception:
                        logger.exception("Cascade TTS purpose ack failed")
                    return

        # §7: after CRM, factual user queries → answer from KB only (no invent).
        if want_kb and self.tenant_id and self._crm_ready:
            if (
                not self._purpose_known
                and hint_req
                and not unsure
                and not short_ack
                and not negative
            ):
                await self._persist_requirement(user_text)
            t_faq = time.monotonic()
            logger.info("Cascade KB retrieve path (post-query): %s", user_text[:120])
            reply = await self._answer_from_kb(user_text)
            follow = (
                " What else would you like to know?"
                if english
                else " Aur aap kya jaanna chahenge?"
            )
            logger.info(
                "Cascade KB done in %.2fs chars=%s",
                time.monotonic() - t_faq,
                len(reply or ""),
            )
            reply = (
                clamp_spoken(reply or "", max_words=24, first_sentence=True)
                or _FAQ_MISS_FALLBACK
            )
            low = reply.lower()
            if "jaanna" not in low and "would you like" not in low:
                reply = f"{reply.rstrip('.।')}." + follow
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS KB reply failed")
            return

        # Mid-call हाँ / जी with nothing to collect — never sit in LLM silence.
        if short_ack and not negative and not want_kb:
            reply = (
                "Ji, boliye — aur kya madad chahiye?"
                if not english
                else "Yes — what else can I help with?"
            )
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS short-ack failed")
            return

        # Pre-CRM catch-all: never sit in LLM while collecting name/mobile/email.
        if not self._crm_ready:
            if not self._reg_name:
                reply = "Sabse pehle, aapka poora naam bataiye?"
            elif not self._reg_mobile:
                party = (
                    self.to_e164
                    if self.call_direction == "outbound"
                    else self.from_e164
                )
                digits = "".join(ch for ch in (party or "") if ch.isdigit())
                reply = (
                    f"Kya main isi number {digits[-10:]} par contact kar sakti hoon?"
                    if len(digits) >= 10
                    else "Aapka contact number bataiye?"
                )
            else:
                reply = "Aapka email bataiye, ya skip bol sakte hain."
            logger.info("Cascade pre-CRM catch-all (skip LLM)")
            self.history.append({"role": "assistant", "content": reply})
            self._spawn(self._persist_role("assistant", reply))
            try:
                await self._speak_text(reply, clamp=False)
            except Exception:
                logger.exception("Cascade TTS pre-CRM catch-all failed")
            return

        allow_tools = bool(self.tool_schemas) and user_turns >= 1
        t_llm = time.monotonic()
        llm_timeout = (
            _LLM_TURN_TIMEOUT_WITH_TOOLS_SEC if allow_tools else _LLM_TURN_TIMEOUT_SEC
        )
        try:
            reply = await asyncio.wait_for(
                chat_reply_for_engine(
                    self.settings,
                    self.voice_engine,
                    instructions=self.instructions,
                    history=self.history[:-1],
                    user_text=user_text,
                    tool_schemas=self.tool_schemas if allow_tools else None,
                    execute_tool=_run_tool if allow_tools else None,
                ),
                timeout=llm_timeout,
            )
            logger.info(
                "Cascade LLM done in %.2fs tools=%s query=%s",
                time.monotonic() - t_llm,
                allow_tools,
                is_query,
            )
            self.usage["llm_turns"] = int(self.usage.get("llm_turns") or 0) + 1
            self._consecutive_failures = 0
        except asyncio.TimeoutError:
            logger.warning(
                "Cascade LLM timeout after %.1fs — fast fallback",
                llm_timeout,
            )
            self._consecutive_failures += 1
            reply = "Ji, thoda slow hai. Phir se boliye?"
        except Exception:
            logger.exception("Cascade LLM error")
            self._consecutive_failures += 1
            reply = "Ji, ek second — phir se boliye?"
            await self._maybe_fail_soft()

        # Keep LLM speech short — long replies = long mute windows for the caller.
        max_words = 20 if self._crm_ready else 16
        reply = (
            clamp_spoken(reply or "", max_words=max_words, first_sentence=True)
            or _EMPTY_REPLY_FALLBACK
        )
        low = (reply or "").lower()
        if (
            self._crm_ready
            and not self._purpose_known
            and not self._purpose_asked
            and "assistance" not in low
            and "madad" not in low
            and "jarurat" not in low
            and "zarurat" not in low
        ):
            if any(
                x in low
                for x in ("save", "saved", "details", "system", "lead", "thank")
            ):
                reply = (
                    f"{reply.rstrip('.।')}. "
                    f"{_purpose_prompt(examples=False, english=english)}"
                )
                self._purpose_asked = True
        self.history.append({"role": "assistant", "content": reply})
        self._spawn(self._persist_role("assistant", reply))
        try:
            await self._speak_text(reply, clamp=False)
        except Exception:
            logger.exception("Cascade TTS reply failed")

    def _arm_listening(self, reason: str) -> None:
        self._listening = True
        self._listen_at = time.monotonic()
        # Recalibrate after TTS so greeting echo doesn't become a fake turn.
        self.vad.reset_calibration()
        if self._rt_asr:
            self._rt_asr.set_listening(True)
        elif self._rt_asr_enabled and self._economy_engine():
            self._spawn(self._ensure_realtime_asr())
        logger.info(
            "Cascade listening armed (%s) realtime=%s",
            reason,
            bool(self._rt_asr and self._rt_asr.ready),
        )
        self._schedule_idle_nudge()

    def _schedule_idle_nudge(self) -> None:
        """If caller goes quiet mid-call, speak once so it never feels muted."""
        if self._idle_nudge_task and not self._idle_nudge_task.done():
            self._idle_nudge_task.cancel()
        self._idle_nudge_task = self._spawn(self._idle_midcall_nudge())

    async def _idle_midcall_nudge(self) -> None:
        try:
            await asyncio.sleep(12.0)
        except asyncio.CancelledError:
            return
        if self._closed or self._busy or not self._listening or self._playback_active:
            return
        # Only nudge after at least one user turn (greeting has its own re-prompt).
        if not any(m.get("role") == "user" for m in self.history):
            return
        if self._idle_nudged:
            return
        if self._last_user_at and (time.monotonic() - self._last_user_at) < 11.0:
            return
        prompt = "Ji, main yahin hoon — aap boliye?"
        logger.info("Cascade idle mid-call nudge")
        self._idle_nudged = True
        self._busy = True
        self._listening = False
        if self._rt_asr:
            self._rt_asr.set_listening(False)
        try:
            await self._speak_text(prompt, clamp=False)
            self.history.append({"role": "assistant", "content": prompt})
            self._spawn(self._persist_role("assistant", prompt))
        except Exception:
            logger.exception("Cascade idle mid-call nudge failed")
        finally:
            self._busy = False
            if not self._closed:
                self._arm_listening("after idle nudge")

    async def _answer_from_kb(self, user_text: str) -> str:
        """
        Hybrid retrieve-then-speak. Speak only from thresholded KB hits.
        On miss: refuse — never invent IID facts via free LLM.
        """
        if not self.tenant_id:
            return _FAQ_MISS_FALLBACK
        query = (user_text or "").strip()
        q_low = query.lower()
        if "pm us" in q_low or _norm_speech(query) in {"pmus", "pm us"}:
            query = "PMEGP scheme kya hai"
        timeout_ms = float(
            getattr(self.settings, "voice_kb_retrieve_timeout_ms", 1800) or 1800
        )
        try:
            from app.knowledge.search import retrieve_for_voice

            async with AsyncSessionLocal() as db:
                hits = await asyncio.wait_for(
                    retrieve_for_voice(
                        db,
                        self.settings,
                        tenant_id=self.tenant_id,
                        query=query,
                        top_k=3,
                        allow_embed=True,
                    ),
                    timeout=max(0.4, timeout_ms / 1000.0),
                )
        except asyncio.TimeoutError:
            logger.warning("Cascade KB retrieve timeout query=%s", query[:80])
            return _FAQ_MISS_FALLBACK
        except Exception:
            logger.exception("Cascade KB retrieve failed")
            return _FAQ_MISS_FALLBACK

        self.usage["tool_calls"] = int(self.usage.get("tool_calls") or 0) + 1
        if not hits:
            logger.info("Cascade kb_miss query=%s", query[:80])
            return _FAQ_MISS_FALLBACK

        # Prefer top hit — keep SHORT for phone so caller can interrupt / ask next.
        # Long dumps (48s contact FAQ) made the agent ignore customer queries.
        top = hits[0] if isinstance(hits[0], dict) else {}
        content = str(top.get("content") or "").strip()
        title = str(top.get("title") or "").strip()
        if not content and title:
            content = title
        if not content:
            return _FAQ_MISS_FALLBACK
        spoken = clamp_spoken(content, max_words=22, first_sentence=True)
        if len(spoken) < 12 and title:
            spoken = clamp_spoken(
                f"{title}. {content}", max_words=22, first_sentence=True
            )
        if spoken:
            logger.info(
                "Cascade kb_hit method=%s title=%s score=%s distance=%s chars=%s",
                top.get("method"),
                title[:60],
                top.get("score"),
                top.get("distance"),
                len(spoken),
            )
            return spoken
        return _FAQ_MISS_FALLBACK

    async def _wait_playout(
        self, checkpoint: str, play_sec: float, *, paced: bool = False
    ) -> None:
        """Block until Vobiz PlayedStream or full audio duration.

        Never arm listen on a short paced cap — that caused mid-sentence cuts
        (timeout at 1.1s while PlayedStream arrived later) and echo ASR turns.
        """
        self._play_done.clear()
        self._await_checkpoint = checkpoint
        # Wait for nearly the full clip + Vobiz drain headroom. Prefer
        # PlayedStream when it arrives earlier; never give up before ~play_sec.
        base = max(float(play_sec or 0.0), 0.4)
        if paced:
            timeout = min(base + 0.55, 22.0)
        else:
            timeout = min(base + 0.35, 22.0)
        try:
            await asyncio.wait_for(self._play_done.wait(), timeout=timeout)
            logger.info("Cascade playout ack checkpoint=%s", checkpoint)
        except asyncio.TimeoutError:
            logger.info(
                "Cascade playout timeout checkpoint=%s waited=%.1fs play_sec=%.1fs",
                checkpoint,
                timeout,
                play_sec,
            )
        finally:
            self._await_checkpoint = None

    async def _speak_text(self, text: str, *, clamp: bool = True) -> None:
        """
        Stream TTS → pace playAudio near realtime → wait for PlayedStream.

        Pacing + playout wait stops listen-during-echo (main 'not working' bug).
        Pass clamp=False for greetings so the language question is not chopped.
        """
        if clamp:
            text = clamp_spoken(text or "")
        else:
            text = (text or "").strip()
        logger.info("Cascade TTS request chars=%s", len(text or ""))
        if not self.stream_id or self._closed or not text:
            return
        if self.voice_engine in {"economy_a", "economy_b"}:
            src_rate = int(
                getattr(self.settings, "sarvam_tts_sample_rate", None)
                or getattr(self.settings, "voxtral_tts_sample_rate", None)
                or 8000
            )
        else:
            src_rate = int(
                getattr(self.settings, "voice_cascade_tts_sample_rate", None) or 24000
            )
        play_rate = 8000
        out_frame = max(2, int(play_rate * 20 / 1000) * 2)
        in_need = out_frame * (src_rate // play_rate)
        self._playback_active = True
        self._listening = False
        if self._rt_asr:
            self._rt_asr.set_listening(False)
        self._play_started_at = time.monotonic()
        self._barge_loud_ms = 0.0
        self.vad.reset()
        self.usage["tts_chars"] = int(self.usage.get("tts_chars") or 0) + len(text)
        buf24 = bytearray()
        sent = 0
        total8 = 0
        t_send0 = time.monotonic()
        first_sent_at: float | None = None
        try:
            async for piece in synthesize_stream_for_engine(
                self.settings, self.voice_engine, text
            ):
                if self._closed or not self._playback_active:
                    break
                buf24.extend(piece)
                while (
                    len(buf24) >= in_need
                    and not self._closed
                    and self._playback_active
                ):
                    block = bytes(buf24[:in_need])
                    del buf24[:in_need]
                    if src_rate == play_rate:
                        chunk8 = block
                    else:
                        chunk8 = downsample_pcm16(
                            block, src_rate=src_rate, dst_rate=play_rate
                        )
                    await self._send_json(
                        play_audio_event(
                            stream_id=self.stream_id,
                            pcm_chunk=chunk8,
                            sample_rate=play_rate,
                        )
                    )
                    sent += 1
                    total8 += len(chunk8)
                    if first_sent_at is None:
                        first_sent_at = time.monotonic()
                        logger.info(
                            "Cascade TTS first playAudio after=%.2fs chars=%s",
                            first_sent_at - t_send0,
                            len(text),
                        )
                    # Burst first ~400ms, then pace near realtime so wall
                    # clock ≈ audio (15ms sleep cap used to race far ahead).
                    if sent > 20:
                        played = total8 / float(play_rate * 2)
                        ahead = played - (time.monotonic() - t_send0)
                        if ahead > 0.28:
                            await asyncio.sleep(min(ahead - 0.20, 0.05))
            if buf24 and not self._closed and self._playback_active and self.stream_id:
                if len(buf24) % 2:
                    buf24.append(0)
                if src_rate == play_rate:
                    chunk8 = bytes(buf24)
                else:
                    chunk8 = downsample_pcm16(
                        bytes(buf24), src_rate=src_rate, dst_rate=play_rate
                    )
                if chunk8:
                    await self._send_json(
                        play_audio_event(
                            stream_id=self.stream_id,
                            pcm_chunk=chunk8,
                            sample_rate=play_rate,
                        )
                    )
                    sent += 1
                    total8 += len(chunk8)
            if not self._closed and self._playback_active and self.stream_id and sent:
                await self._send_json(
                    checkpoint_event(stream_id=self.stream_id, name="tts")
                )
            play_sec = total8 / float(play_rate * 2) if total8 else 0.0
            logger.info(
                "Cascade TTS streamed chunks=%s bytes8k=%s sec=%.2f barged=%s",
                sent,
                total8,
                play_sec,
                not self._playback_active,
            )
            # Give Vobiz a moment to buffer before checkpoint/wait.
            if sent and not self._closed and self._playback_active:
                await asyncio.sleep(0.05)
            if sent == 0 and not self._closed and self._playback_active:
                pcm, sr = await synthesize_for_engine(
                    self.settings, self.voice_engine, text
                )
                if pcm:
                    if sr != play_rate:
                        pcm = downsample_pcm16(pcm, src_rate=sr, dst_rate=play_rate)
                    await self._play_pcm(
                        pcm, sample_rate=play_rate, checkpoint="tts-fallback"
                    )
                    return
            if sent and not self._closed and self._playback_active:
                await self._wait_playout("tts", play_sec, paced=True)
        except Exception:
            if self._closed:
                logger.info("Cascade TTS aborted — websocket closed")
            else:
                logger.exception("Cascade streamed TTS failed — falling back")
                try:
                    pcm, sr = await synthesize_for_engine(
                        self.settings, self.voice_engine, text
                    )
                    if pcm and not self._closed:
                        if sr != play_rate:
                            pcm = downsample_pcm16(
                                pcm, src_rate=sr, dst_rate=play_rate
                            )
                        await self._play_pcm(
                            pcm, sample_rate=play_rate, checkpoint="tts-fallback"
                        )
                except Exception:
                    if self._closed:
                        logger.info("Cascade TTS fallback skipped — websocket closed")
                    else:
                        logger.exception("Cascade TTS fallback failed")
        finally:
            self._playback_active = False
            if not self._busy and not self._closed:
                self._arm_listening("after TTS")
            logger.info("Cascade TTS speak finished")

    async def _play_pcm(
        self,
        pcm: bytes,
        *,
        sample_rate: int,
        checkpoint: str,
        arm_barge_in: bool = False,
    ) -> None:
        del arm_barge_in  # barge-in disabled (false clears aborted TTS)
        if not self.stream_id or self._closed:
            return
        self._playback_active = True
        self._listening = False
        self._play_started_at = time.monotonic()
        self._barge_loud_ms = 0.0
        self.vad.reset()
        sent = 0
        play_sec = len(pcm) / float(sample_rate * 2) if pcm else 0.0
        try:
            for chunk in chunk_pcm(pcm, sample_rate=sample_rate, chunk_ms=20):
                if self._closed:
                    break
                await self._send_json(
                    play_audio_event(
                        stream_id=self.stream_id,
                        pcm_chunk=chunk,
                        sample_rate=sample_rate,
                    )
                )
                sent += 1
                await asyncio.sleep(0.018)
            if not self._closed and self.stream_id:
                await self._send_json(
                    checkpoint_event(stream_id=self.stream_id, name=checkpoint)
                )
            logger.info(
                "Cascade playAudio checkpoint=%s chunks=%s rate=%s sec=%.2f",
                checkpoint,
                sent,
                sample_rate,
                play_sec,
            )
            if not self._closed and sent:
                await self._wait_playout(checkpoint, play_sec, paced=True)
        finally:
            self._playback_active = False
            logger.info("Cascade play done checkpoint=%s chunks=%s", checkpoint, sent)

    async def _barge_in(self) -> None:
        """Caller interrupted agent TTS — clear Vobiz buffer and resume listen."""
        if not self.stream_id or self._closed:
            return
        logger.info("Cascade barge-in clearAudio stream_id=%s", self.stream_id)
        self._playback_active = False
        self._play_done.set()
        try:
            await self._send_json(clear_audio_event(stream_id=self.stream_id))
        except Exception:
            logger.exception("Cascade clearAudio failed")
        if not self._busy and not self._closed:
            self._arm_listening("barge-in")

    async def _maybe_fail_soft(self) -> None:
        """Phase 4 hook: after repeated failures, apologize (Premium fallback TBD)."""
        if self._consecutive_failures < 3:
            return
        meta_note = "cascade_soft_fail"
        logger.warning(
            "Cascade consecutive failures=%s — %s (premium fallback not auto)",
            self._consecutive_failures,
            meta_note,
        )
        if self.voice_call_id is not None:
            try:
                async with AsyncSessionLocal() as session:
                    call = await session.get(VoiceCall, self.voice_call_id)
                    if call is not None:
                        m = dict(call.metadata_json or {})
                        m["cascade_fallback_suggested"] = True
                        m["cascade_failures"] = self._consecutive_failures
                        call.metadata_json = m
                        flag_modified(call, "metadata_json")
                        await session.commit()
            except Exception:
                logger.exception("Cascade fail-soft meta stamp failed")
        try:
            await self._speak_text(
                "I'm having trouble hearing you. Please try again later."
            )
        except Exception:
            pass
        self._consecutive_failures = 0

    @staticmethod
    def _is_ws_gone(exc: BaseException) -> bool:
        name = type(exc).__name__
        if name in {
            "ClientDisconnected",
            "WebSocketDisconnect",
            "WebSocketDisconnected",
            "InvalidState",
            "ConnectionClosed",
            "ConnectionClosedError",
            "ConnectionClosedOK",
        }:
            return True
        msg = str(exc).lower()
        return (
            "connection is closing" in msg
            or "not connected" in msg
            or "cannot call \"send\"" in msg
        )

    async def _send_json(self, payload: dict[str, Any]) -> bool:
        """Send WS JSON. Returns False if the socket is already/just closed."""
        if self._closed:
            return False
        async with self._send_lock:
            if self._closed:
                return False
            try:
                await self.websocket.send_text(json.dumps(payload))
                return True
            except Exception as exc:
                if self._is_ws_gone(exc):
                    self._closed = True
                    logger.info(
                        "Cascade websocket closed during send (%s)",
                        type(exc).__name__,
                    )
                    return False
                raise

    async def _persist_role(self, role: str, text: str) -> None:
        if self.voice_call_id is None or not self.tenant_id:
            return
        try:
            await append_transcript(
                call_id=self.voice_call_id,
                tenant_id=self.tenant_id,
                role=role,
                text=text,
            )
        except Exception:
            logger.exception("Cascade transcript persist failed role=%s", role)

    def _spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._tasks.add(task)

        def _done(t: asyncio.Task[Any]) -> None:
            self._tasks.discard(t)
            if t.cancelled():
                return
            exc = t.exception()
            if exc is not None:
                logger.exception("Cascade task failed: %s", exc)

        task.add_done_callback(_done)
        return task

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._playback_active = False
        if self._rt_asr is not None:
            try:
                await self._rt_asr.stop()
            except Exception:
                logger.exception("Cascade realtime ASR stop failed")
            self._rt_asr = None
        self.unregister(self)
        self._play_done.set()
        for task in list(self._tasks):
            task.cancel()
        logger.info(
            "Cascade close call_uuid=%s stream_id=%s frames=%s bytes=%s",
            self.call_uuid,
            self.stream_id,
            self.media_frames,
            self.media_bytes,
        )
        if self.voice_call_id is None:
            return
        try:
            should_complete = False
            async with AsyncSessionLocal() as session:
                call = await session.get(VoiceCall, self.voice_call_id)
                if call is None:
                    return
                meta = dict(call.metadata_json or {})
                meta["cascade_media_frames"] = self.media_frames
                meta["cascade_media_bytes"] = self.media_bytes
                meta["cascade_phase"] = 2
                meta["cascade_usage"] = dict(self.usage)
                call.metadata_json = meta
                flag_modified(call, "metadata_json")
                should_complete = call.status in {
                    "active",
                    "ringing",
                    "queued",
                }
                await session.commit()
            if should_complete:
                await complete_call(call_id=self.voice_call_id, status="completed")
        except Exception:
            logger.exception(
                "Cascade close persist failed vcid=%s", self.voice_call_id
            )
