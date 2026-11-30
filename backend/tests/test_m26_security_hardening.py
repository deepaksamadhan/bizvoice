"""M2.6: credential encryption, rate limits, security headers."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.config import Settings, clear_settings_cache, cors_origins_list
from app.main import app
from app.security.credentials import (
    CredentialsConfigError,
    is_sealed,
    seal_secret,
    unseal_secret,
)
from app.security.rate_limit import (
    SlidingWindowLimiter,
    enforce_rate_limit,
    reset_rate_limiter_for_tests,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_limiter():
    reset_rate_limiter_for_tests()
    yield
    reset_rate_limiter_for_tests()
    clear_settings_cache()


def test_seal_unseal_roundtrip():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        credentials_encryption_key="x" * 32 + "-m26-test-key-extra",
        app_env="development",
    )
    sealed = seal_secret("EAABsupersecrettoken", settings)
    assert sealed is not None
    assert is_sealed(sealed)
    assert "EAABsupersecrettoken" not in sealed
    assert unseal_secret(sealed, settings) == "EAABsupersecrettoken"


def test_legacy_plaintext_passthrough():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        credentials_encryption_key="y" * 40,
        app_env="development",
    )
    assert unseal_secret("plain-legacy-token", settings) == "plain-legacy-token"


def test_production_requires_encryption_key_on_seal():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        credentials_encryption_key="",
        app_env="production",
    )
    with pytest.raises(CredentialsConfigError):
        seal_secret("token", settings)


def test_cors_origins_from_env():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        cors_allow_origins="https://app.example.com, https://admin.example.com",
    )
    assert cors_origins_list(settings) == [
        "https://app.example.com",
        "https://admin.example.com",
    ]


def test_security_headers_on_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("referrer-policy") == "no-referrer"


def test_api_paths_get_no_store_cache_control():
    # Unauthenticated → 401, but headers still applied
    response = client.get("/v1/auth/me")
    assert response.status_code in {401, 403}
    assert "no-store" in (response.headers.get("cache-control") or "")


def test_sliding_window_limiter_trips():
    lim = SlidingWindowLimiter()
    for _ in range(3):
        lim.hit("k", limit=3, window_sec=60)
    with pytest.raises(HTTPException) as exc:
        lim.hit("k", limit=3, window_sec=60)
    assert exc.value.status_code == 429


def test_enforce_rate_limit_uses_client_ip():
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "path": "/v1/auth/login",
        "raw_path": b"/v1/auth/login",
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": [],
        "client": ("203.0.113.10", 12345),
        "server": ("test", 80),
    }
    request = Request(scope)
    for _ in range(2):
        enforce_rate_limit(request, bucket="test.auth", limit=2, window_sec=60)
    with pytest.raises(HTTPException) as exc:
        enforce_rate_limit(request, bucket="test.auth", limit=2, window_sec=60)
    assert exc.value.status_code == 429


def test_wrong_key_cannot_unseal():
    a = Settings(
        _env_file=None,  # type: ignore[call-arg]
        credentials_encryption_key="a" * 40,
        app_env="development",
    )
    b = Settings(
        _env_file=None,  # type: ignore[call-arg]
        credentials_encryption_key="b" * 40,
        app_env="development",
    )
    sealed = seal_secret("secret-value", a)
    with pytest.raises(CredentialsConfigError):
        unseal_secret(sealed, b)
