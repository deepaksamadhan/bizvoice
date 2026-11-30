"""API key generate / hash / verify (M2.4). Never store or log raw secrets."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from app.config import Settings

# bv_<env>_<8 hex>_<urlsafe secret>
_KEY_RE = re.compile(
    r"^bv_(?P<env>[a-z0-9]+)_(?P<prefix>[a-f0-9]{8})_(?P<secret>[A-Za-z0-9_-]{32,})$"
)


class ApiKeyConfigError(RuntimeError):
    """API_KEY_PEPPER missing or too short — fail closed."""


@dataclass(frozen=True)
class GeneratedApiKey:
    raw_key: str
    key_prefix: str
    key_hash: str


def looks_like_api_key(token: str) -> bool:
    """Heuristic: BizVoice API keys start with ``bv_`` (JWT does not)."""
    return bool(token) and token.startswith("bv_")


def parse_key_prefix(raw_key: str) -> str | None:
    """Return indexed prefix ``bv_<env>_<8hex>`` or None if format invalid."""
    m = _KEY_RE.match((raw_key or "").strip())
    if not m:
        return None
    return f"bv_{m.group('env')}_{m.group('prefix')}"


def _require_pepper(settings: Settings) -> str:
    pepper = (settings.api_key_pepper or "").strip()
    if len(pepper) < 16:
        raise ApiKeyConfigError(
            "API_KEY_PEPPER is not configured (min 16 characters)"
        )
    return pepper


def hash_api_key(raw_key: str, settings: Settings) -> str:
    """HMAC-SHA256(pepper, raw_key) as hex (64 chars)."""
    pepper = _require_pepper(settings)
    return hmac.new(
        pepper.encode("utf-8"),
        raw_key.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_api_key(*, env: str = "live", settings: Settings) -> GeneratedApiKey:
    """Create a high-entropy key. Raw value returned once to the caller."""
    env_clean = re.sub(r"[^a-z0-9]", "", (env or "live").lower()) or "live"
    prefix8 = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    key_prefix = f"bv_{env_clean}_{prefix8}"
    raw_key = f"{key_prefix}_{secret}"
    return GeneratedApiKey(
        raw_key=raw_key,
        key_prefix=key_prefix,
        key_hash=hash_api_key(raw_key, settings),
    )


def verify_api_key(raw_key: str, stored_hash: str, settings: Settings) -> bool:
    """Constant-time compare of HMAC digest."""
    try:
        expected = hash_api_key(raw_key, settings)
    except ApiKeyConfigError:
        return False
    return hmac.compare_digest(expected, stored_hash)
