"""Local-disk blob storage for CRM attachments.

Keys are ``<tenant_id>/<contact_id>/<uuid>`` so files never collide and
user-supplied filenames never reach the filesystem path.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import Settings

_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


def storage_root(settings: Settings) -> Path:
    root = Path(settings.attachments_dir)
    if not root.is_absolute():
        root = _BACKEND_ROOT / root
    return root


def _resolve(settings: Settings, key: str) -> Path:
    root = storage_root(settings).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("Invalid storage key")
    return path


def _safe(segment: str, fallback: str) -> str:
    return "".join(ch for ch in segment if ch.isalnum() or ch in "-_") or fallback


def save_bytes(settings: Settings, tenant_id: str, contact_id: uuid.UUID, data: bytes) -> str:
    key = f"{_safe(tenant_id, 'tenant')}/{_safe(str(contact_id), 'contact')}/{uuid.uuid4().hex}"
    path = _resolve(settings, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def file_path(settings: Settings, key: str) -> Path:
    return _resolve(settings, key)


def delete_key(settings: Settings, key: str) -> None:
    try:
        _resolve(settings, key).unlink(missing_ok=True)
    except ValueError:
        return
