"""Shared pytest fixtures."""

from __future__ import annotations

import pytest

from app.security.rate_limit import reset_rate_limiter_for_tests


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Keep login/WhatsApp limits from leaking across tests in one full run."""
    reset_rate_limiter_for_tests()
    yield
    reset_rate_limiter_for_tests()
