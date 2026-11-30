"""AI catch-up insights for a contact record (HubSpot Breeze-style).

Builds a compact context from the contact's properties, timeline, voice call
transcripts and open tasks, asks OpenAI for a strict JSON payload, and caches
the result in ``crm_contact_insights``.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crm.service import contact_timeline_page, linked_voice_calls
from app.db.models.contact import Contact
from app.db.models.crm_contact_insight import CrmContactInsight
from app.db.models.crm_task import CrmTask
from app.db.models.voice_message import VoiceMessage

logger = logging.getLogger(__name__)

MAX_SOURCES = 40
MAX_TRANSCRIPT_CHARS = 1200
SENTIMENT_LABELS = {"positive", "neutral", "negative", "mixed"}

SYSTEM_PROMPT = """You are a CRM assistant that helps a sales/support rep catch up on a contact.
Use ONLY the provided context. Never invent facts, names, dates, or numbers.
Cite sources by their id (e.g. "S3") in each item's "sources" list.
Return strict JSON with exactly these keys:
{
  "summary_points": [{"text": str, "sources": [str]}],          // 2-5 concise bullets
  "suggested_actions": [{"text": str, "sources": [str]}],       // 1-4 next best actions
  "recent_interactions": [{"text": str, "sources": [str]}],     // up to 4, newest first
  "sentiment": {"label": "positive|neutral|negative|mixed", "score": number 0-1, "explanation": str},
  "challenges": [{"text": str, "sources": [str]}],
  "positive_feedback": [{"text": str, "sources": [str]}]
}
Use empty lists when there is no evidence. Keep each text under 220 characters."""

ASK_PROMPT = """You are a CRM assistant answering a rep's question about one contact.
Use ONLY the provided context; say plainly when the context does not contain the answer.
Return strict JSON: {"answer": str, "sources": [str]} citing source ids like "S2"."""


def insights_enabled(settings: Settings) -> bool:
    return bool((settings.openai_api_key or "").strip())


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


async def build_context(
    session: AsyncSession, *, tenant_id: str, contact: Contact
) -> tuple[str, list[dict[str, Any]], datetime | None]:
    """Return (context text, sources list, newest source timestamp)."""
    page = await contact_timeline_page(
        session, tenant_id=tenant_id, contact_id=contact.id, limit=MAX_SOURCES
    )
    calls = {
        str(c.id): c
        for c in await linked_voice_calls(session, tenant_id=tenant_id, contact=contact)
    }

    sources: list[dict[str, Any]] = []
    lines: list[str] = []
    newest: datetime | None = None
    for idx, item in enumerate(page["items"], start=1):
        sid = f"S{idx}"
        occurred = item.get("occurred_at")
        if occurred:
            try:
                ts = datetime.fromisoformat(occurred)
                newest = ts if newest is None or ts > newest else newest
            except ValueError:
                pass
        sources.append(
            {
                "id": sid,
                "kind": item["kind"],
                "item_id": item["id"],
                "category": item.get("category"),
                "label": item.get("subject") or item.get("category") or "Activity",
                "occurred_at": occurred,
            }
        )
        body = (item.get("body") or "").strip()
        detail = body[:600]
        if item["kind"] == "voice_call" and item["id"] in calls:
            messages = (
                await session.scalars(
                    select(VoiceMessage)
                    .where(
                        VoiceMessage.call_id == calls[item["id"]].id,
                        VoiceMessage.tenant_id == tenant_id,
                    )
                    .order_by(VoiceMessage.created_at.asc())
                    .limit(30)
                )
            ).all()
            transcript = " | ".join(f"{m.role}: {m.text}" for m in messages if m.text)
            if transcript:
                detail = f"{detail}\nTranscript: {transcript[:MAX_TRANSCRIPT_CHARS]}".strip()
        lines.append(
            f"[{sid}] {occurred or 'unknown time'} · {item.get('category')} · "
            f"{item.get('subject') or ''}\n{detail}".strip()
        )

    tasks = (
        await session.scalars(
            select(CrmTask)
            .where(
                CrmTask.tenant_id == tenant_id,
                CrmTask.contact_id == contact.id,
                CrmTask.status.in_(
                    ("not_started", "in_progress", "waiting", "open")
                ),
            )
            .order_by(CrmTask.due_at.asc().nulls_last())
            .limit(10)
        )
    ).all()
    task_lines = [
        f"- {t.title} (due {_iso(t.due_at) or 'no date'}, priority {t.priority})"
        for t in tasks
    ]

    profile = {
        "name": contact.full_name,
        "email": contact.email,
        "phone": contact.phone_e164,
        "company": contact.company,
        "city": contact.city,
        "lifecycle_stage": contact.lifecycle_status,
        "lead_status": contact.lead_status,
        "source": contact.source,
        "notes": (contact.notes or "")[:800] or None,
    }
    text = (
        "CONTACT PROFILE\n"
        + json.dumps({k: v for k, v in profile.items() if v}, ensure_ascii=False)
        + "\n\nOPEN TASKS\n"
        + ("\n".join(task_lines) or "(none)")
        + "\n\nTIMELINE (newest first)\n"
        + ("\n\n".join(lines) or "(no activity yet)")
    )
    return text, sources, newest


def _clean_points(raw: Any, valid_ids: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return out
    for entry in raw[:6]:
        if isinstance(entry, str):
            entry = {"text": entry, "sources": []}
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        srcs = [s for s in entry.get("sources") or [] if isinstance(s, str) and s in valid_ids]
        out.append({"text": text[:400], "sources": srcs})
    return out


def normalize_payload(raw: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    valid = {s["id"] for s in sources}
    sentiment = raw.get("sentiment") if isinstance(raw.get("sentiment"), dict) else {}
    label = str(sentiment.get("label") or "neutral").lower()
    try:
        score = float(sentiment.get("score", 0.5))
    except (TypeError, ValueError):
        score = 0.5
    return {
        "summary_points": _clean_points(raw.get("summary_points"), valid),
        "suggested_actions": _clean_points(raw.get("suggested_actions"), valid),
        "recent_interactions": _clean_points(raw.get("recent_interactions"), valid),
        "sentiment": {
            "label": label if label in SENTIMENT_LABELS else "neutral",
            "score": max(0.0, min(1.0, score)),
            "explanation": str(sentiment.get("explanation") or "")[:400],
        },
        "challenges": _clean_points(raw.get("challenges"), valid),
        "positive_feedback": _clean_points(raw.get("positive_feedback"), valid),
        "sources": sources,
    }


async def _complete_json(settings: Settings, system: str, user: str) -> dict[str, Any]:
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    completion = await client.chat.completions.create(
        model=settings.openai_responses_model,
        response_format={"type": "json_object"},
        temperature=0.2,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    content = completion.choices[0].message.content or "{}"
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        logger.warning("Insights model returned non-JSON content")
        return {}
    return data if isinstance(data, dict) else {}


def serialize(row: CrmContactInsight | None, *, enabled: bool, newest: datetime | None = None) -> dict[str, Any]:
    if row is None:
        return {"enabled": enabled, "insights": None, "generated_at": None, "stale": True}
    stale = bool(newest and row.generated_at and newest > row.generated_at)
    return {
        "enabled": enabled,
        "insights": row.payload,
        "generated_at": _iso(row.generated_at),
        "model": row.model,
        "source_count": row.source_count,
        "stale": stale,
    }


async def get_cached(session: AsyncSession, *, tenant_id: str, contact_id: UUID) -> CrmContactInsight | None:
    return await session.scalar(
        select(CrmContactInsight).where(
            CrmContactInsight.tenant_id == tenant_id,
            CrmContactInsight.contact_id == contact_id,
        )
    )


async def refresh_insights(
    session: AsyncSession, settings: Settings, *, tenant_id: str, contact: Contact
) -> CrmContactInsight:
    context, sources, _ = await build_context(session, tenant_id=tenant_id, contact=contact)
    if sources:
        raw = await _complete_json(settings, SYSTEM_PROMPT, context)
    else:
        raw = {
            "summary_points": [
                {"text": "No interactions recorded yet for this contact.", "sources": []}
            ],
            "suggested_actions": [
                {"text": "Log a call, email or note to start building history.", "sources": []}
            ],
            "sentiment": {"label": "neutral", "score": 0.5, "explanation": "No interactions to assess."},
        }
    payload = normalize_payload(raw, sources)
    row = await get_cached(session, tenant_id=tenant_id, contact_id=contact.id)
    now = datetime.now(timezone.utc)
    if row is None:
        row = CrmContactInsight(tenant_id=tenant_id, contact_id=contact.id)
        session.add(row)
    row.payload = payload
    row.source_count = len(sources)
    row.model = settings.openai_responses_model if sources else None
    row.generated_at = now
    await session.flush()
    return row


async def ask_about_contact(
    session: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    contact: Contact,
    question: str,
) -> dict[str, Any]:
    context, sources, _ = await build_context(session, tenant_id=tenant_id, contact=contact)
    raw = await _complete_json(
        settings, ASK_PROMPT, f"{context}\n\nQUESTION\n{question.strip()[:1000]}"
    )
    valid = {s["id"] for s in sources}
    cited = [s for s in raw.get("sources") or [] if isinstance(s, str) and s in valid]
    return {
        "answer": str(raw.get("answer") or "I couldn't find that in this contact's history.").strip(),
        "sources": [s for s in sources if s["id"] in cited],
    }
