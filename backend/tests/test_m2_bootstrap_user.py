"""M2.6 bootstrap_user.py on disposable DB only."""

from __future__ import annotations

import os
import subprocess

import pytest

from app.db.disposable_guard import validate_disposable_db_name
from tests.m1_disposable import (
    BACKEND_ROOT,
    alembic,
    live_bizvoice_untouched,
    psql_ok,
    psql_scalar,
    recreate_disposable_db,
)

SCRIPT = BACKEND_ROOT / "scripts" / "bootstrap_user.py"
BOOT_DB = "bizvoice_m2_0004_keys"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def boot_db():
    validate_disposable_db_name(BOOT_DB, allow_live=False)
    recreate_disposable_db(BOOT_DB)
    alembic("upgrade", "head", db_name=BOOT_DB)
    result = psql_ok(
        BOOT_DB,
        "INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled) "
        "VALUES ('t_boot', 'Boot', 'active', true, true);",
    )
    assert result.returncode == 0, result.stderr
    return BOOT_DB


def test_bootstrap_creates_owner(boot_db):
    result = subprocess.run(
        [
            str(BACKEND_ROOT / ".venv" / "bin" / "python"),
            str(SCRIPT),
            "--db-name",
            boot_db,
            "--email",
            "boot@example.com",
            "--password",
            "BootstrapPass99!",
            "--tenant-id",
            "t_boot",
            "--role",
            "owner",
        ],
        cwd=str(BACKEND_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "created user" in result.stdout
    assert "BootstrapPass99!" not in result.stdout
    assert "BootstrapPass99!" not in result.stderr

    assert (
        psql_scalar(boot_db, "SELECT email FROM users WHERE email = 'boot@example.com';")
        == "boot@example.com"
    )
    role = psql_scalar(
        boot_db,
        "SELECT m.role FROM memberships m "
        "JOIN users u ON u.id = m.user_id "
        "WHERE u.email = 'boot@example.com' AND m.tenant_id = 't_boot';",
    )
    assert role == "owner"


def test_bootstrap_refuses_live_without_flags():
    env = os.environ.copy()
    env.pop("ALEMBIC_ALLOW_LIVE", None)
    env.pop("BOOTSTRAP_ALLOW_LIVE", None)
    result = subprocess.run(
        [
            str(BACKEND_ROOT / ".venv" / "bin" / "python"),
            str(SCRIPT),
            "--db-name",
            "bizvoice",
            "--email",
            "x@example.com",
            "--password",
            "BootstrapPass99!",
            "--tenant-id",
            "t_local",
        ],
        cwd=str(BACKEND_ROOT),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode != 0
    assert "Refusing" in (result.stdout + result.stderr)
