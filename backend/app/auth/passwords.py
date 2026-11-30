"""Argon2id password hashing. Never log passwords or hashes."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Singleton hasher (Argon2id by default in argon2-cffi).
_hasher = PasswordHasher()


def normalize_email(email: str) -> str:
    """Strip whitespace and lowercase for consistent identity matching."""
    return (email or "").strip().lower()


def hash_password(password: str) -> str:
    """Return an Argon2id password hash. Never store plaintext."""
    if not password:
        raise ValueError("password must be non-empty")
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time verification. Returns False on any mismatch or bad hash."""
    if not password_hash or password is None:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    except Exception:
        # Fail closed — never raise auth details to callers.
        return False
