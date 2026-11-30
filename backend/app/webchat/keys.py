"""Website chat widget + session token hashing."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from app.config import Settings

_WIDGET_KEY_RE = re.compile(
    r"^bw_(?P<env>[a-z0-9]+)_(?P<prefix>[a-f0-9]{8})_(?P<secret>[A-Za-z0-9_-]{32,})$"
)


class WebchatKeyConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class GeneratedWidgetKey:
    raw_key: str
    key_prefix: str
    key_hash: str


def _require_pepper(settings: Settings) -> str:
    pepper = (settings.api_key_pepper or "").strip()
    if len(pepper) < 16:
        raise WebchatKeyConfigError(
            "API_KEY_PEPPER is not configured (min 16 characters)"
        )
    return pepper


def hash_secret(raw: str, settings: Settings) -> str:
    pepper = _require_pepper(settings)
    return hmac.new(
        pepper.encode("utf-8"),
        raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_widget_key(*, env: str = "live", settings: Settings) -> GeneratedWidgetKey:
    env_clean = re.sub(r"[^a-z0-9]", "", (env or "live").lower()) or "live"
    prefix8 = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    key_prefix = f"bw_{env_clean}_{prefix8}"
    raw_key = f"{key_prefix}_{secret}"
    return GeneratedWidgetKey(
        raw_key=raw_key,
        key_prefix=key_prefix,
        key_hash=hash_secret(raw_key, settings),
    )


def parse_widget_key_prefix(raw_key: str) -> str | None:
    m = _WIDGET_KEY_RE.match((raw_key or "").strip())
    if not m:
        return None
    return f"bw_{m.group('env')}_{m.group('prefix')}"


def verify_secret(raw: str, stored_hash: str, settings: Settings) -> bool:
    try:
        expected = hash_secret(raw, settings)
    except WebchatKeyConfigError:
        return False
    return hmac.compare_digest(expected, stored_hash or "")


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)
