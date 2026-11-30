"""Unit tests for WhatsApp keyword flow + greeting helpers."""

from __future__ import annotations

import asyncio

from app.bizchat.flow import run_flow_reply
from app.bizchat.reply import prepare_bizchat_reply
from app.config import Settings


def test_flow_matches_keyword():
    reply, matched = run_flow_reply(
        {
            "steps": [
                {"match": ["hi", "hello"], "reply": "Welcome {name}!"},
                {"match": ["1", "sales"], "reply": "Sales queue."},
            ]
        },
        message_text="Hello there",
        contact_name="Sam",
    )
    assert matched is True
    assert reply == "Welcome Sam!"


def test_hybrid_unmatched_returns_none():
    reply, matched = run_flow_reply(
        {
            "steps": [{"match": ["menu"], "reply": "Pick 1"}],
            "fallback_to_ai": True,
        },
        message_text="What are your hours?",
    )
    assert matched is False
    assert reply is None


def test_greeting_on_empty_message():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        openai_api_key="",
    )

    async def _run():
        return await prepare_bizchat_reply(
            settings,
            from_phone="15551212",
            message_text="",
            greeting="Namaste — how can we help?",
            history=[],
        )

    assert asyncio.run(_run()) == "Namaste — how can we help?"
