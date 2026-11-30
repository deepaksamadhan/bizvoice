"""Encrypt/decrypt sensitive fields at rest (Fernet). M2.6.

Ciphertext is stored in the same Text columns with prefix ``bv1:``.
Legacy plaintext values (no prefix) are returned unchanged on read.
"""

from __future__ import annotations

import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken

from app.config import Settings

logger = logging.getLogger(__name__)

_PREFIX = "bv1:"


class CredentialsConfigError(RuntimeError):
    """CREDENTIALS_ENCRYPTION_KEY missing or too short."""


def _fernet(settings: Settings) -> Fernet:
    raw = (settings.credentials_encryption_key or "").strip()
    if len(raw) < 32:
        raise CredentialsConfigError(
            "CREDENTIALS_ENCRYPTION_KEY is not configured (min 32 characters)"
        )
    # Stable 32-byte key material → url-safe Fernet key
    digest = hashlib.sha256(raw.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encryption_configured(settings: Settings) -> bool:
    return len((settings.credentials_encryption_key or "").strip()) >= 32


def seal_secret(value: str | None, settings: Settings) -> str | None:
    """Encrypt a secret for DB storage. None/empty stays None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.startswith(_PREFIX):
        return text  # already sealed
    if not encryption_configured(settings):
        if (settings.app_env or "").strip().lower() in {
            "production",
            "prod",
            "staging",
        }:
            raise CredentialsConfigError(
                "CREDENTIALS_ENCRYPTION_KEY required to store secrets in "
                f"{settings.app_env}"
            )
        logger.warning(
            "Storing WhatsApp credential in plaintext — set CREDENTIALS_ENCRYPTION_KEY"
        )
        return text
    token = _fernet(settings).encrypt(text.encode("utf-8")).decode("ascii")
    return f"{_PREFIX}{token}"


def unseal_secret(value: str | None, settings: Settings) -> str | None:
    """Decrypt a sealed secret; pass through legacy plaintext."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if not text.startswith(_PREFIX):
        return text
    ciphertext = text[len(_PREFIX) :]
    if not encryption_configured(settings):
        raise CredentialsConfigError(
            "Encrypted credential present but CREDENTIALS_ENCRYPTION_KEY is not set"
        )
    try:
        return _fernet(settings).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise CredentialsConfigError(
            "Failed to decrypt credential — wrong CREDENTIALS_ENCRYPTION_KEY?"
        ) from exc


def is_sealed(value: str | None) -> bool:
    return bool(value) and str(value).startswith(_PREFIX)
