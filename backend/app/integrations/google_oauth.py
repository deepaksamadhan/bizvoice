"""Google OAuth + Calendar/Contacts sync helpers."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.calendar_event import CalendarEvent
from app.db.models.contact import Contact
from app.db.models.integration import IntegrationConnection
from app.security.credentials import seal_secret, unseal_secret

logger = logging.getLogger(__name__)

PROVIDER = "google"
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_PEOPLE = "https://people.googleapis.com/v1/people/me/connections"
GOOGLE_CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

SCOPES = [
    "https://www.googleapis.com/auth/contacts.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
    "openid",
    "email",
]


def google_configured(settings: Settings) -> bool:
    return bool(
        (settings.google_client_id or "").strip()
        and (settings.google_client_secret or "").strip()
        and (settings.google_redirect_uri or "").strip()
    )


def build_auth_url(*, settings: Settings, state: str) -> str:
    params = {
        "client_id": settings.google_client_id.strip(),
        "redirect_uri": settings.google_redirect_uri.strip(),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH}?{urlencode(params)}"


async def exchange_code(*, settings: Settings, code: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=8.0)) as client:
        resp = await client.post(
            GOOGLE_TOKEN,
            data={
                "code": code,
                "client_id": settings.google_client_id.strip(),
                "client_secret": settings.google_client_secret.strip(),
                "redirect_uri": settings.google_redirect_uri.strip(),
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def refresh_access_token(*, settings: Settings, refresh_token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=8.0)) as client:
        resp = await client.post(
            GOOGLE_TOKEN,
            data={
                "client_id": settings.google_client_id.strip(),
                "client_secret": settings.google_client_secret.strip(),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def get_google_connection(
    db: AsyncSession, *, tenant_id: str
) -> IntegrationConnection | None:
    return (
        await db.scalars(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.tenant_id == tenant_id,
                IntegrationConnection.provider == PROVIDER,
            )
            .order_by(IntegrationConnection.created_at.desc())
        )
    ).first()


async def upsert_google_tokens(
    db: AsyncSession,
    *,
    tenant_id: str,
    settings: Settings,
    token_payload: dict[str, Any],
    sync_prefs: dict[str, Any] | None = None,
) -> IntegrationConnection:
    refresh = token_payload.get("refresh_token")
    access = token_payload.get("access_token")
    expires_in = token_payload.get("expires_in")
    row = await get_google_connection(db, tenant_id=tenant_id)
    cfg: dict[str, Any] = {}
    if row and isinstance(row.config_json, dict):
        cfg = dict(row.config_json)
    if sync_prefs:
        cfg["sync"] = {**(cfg.get("sync") or {}), **sync_prefs}
    if expires_in:
        cfg["expires_at"] = datetime.now(timezone.utc).timestamp() + float(expires_in)
    if access:
        cfg["access_token"] = seal_secret(access, settings)
    sealed_refresh = seal_secret(refresh, settings) if refresh else None

    if row is None:
        if not sealed_refresh:
            raise ValueError("Google did not return a refresh_token; reconnect with consent")
        row = IntegrationConnection(
            id=uuid4(),
            tenant_id=tenant_id,
            provider=PROVIDER,
            name="Google Calendar & Contacts",
            status="active",
            base_url="https://www.googleapis.com",
            auth_type="oauth2",
            auth_secret=sealed_refresh,
            config_json=cfg,
        )
        db.add(row)
    else:
        if sealed_refresh:
            row.auth_secret = sealed_refresh
        row.status = "active"
        row.config_json = cfg
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return row


async def resolve_access_token(
    db: AsyncSession,
    *,
    tenant_id: str,
    settings: Settings,
) -> str:
    row = await get_google_connection(db, tenant_id=tenant_id)
    if row is None or row.status != "active":
        raise ValueError("Google is not connected")
    cfg = dict(row.config_json or {})
    sealed_access = cfg.get("access_token")
    expires_at = float(cfg.get("expires_at") or 0)
    now = datetime.now(timezone.utc).timestamp()
    if sealed_access and expires_at > now + 60:
        token = unseal_secret(sealed_access, settings)
        if token:
            return token
    refresh = unseal_secret(row.auth_secret, settings)
    if not refresh:
        raise ValueError("Google refresh token missing — reconnect")
    payload = await refresh_access_token(settings=settings, refresh_token=refresh)
    access = payload.get("access_token")
    if not access:
        raise ValueError("Failed to refresh Google access token")
    cfg["access_token"] = seal_secret(access, settings)
    if payload.get("expires_in"):
        cfg["expires_at"] = now + float(payload["expires_in"])
    if payload.get("refresh_token"):
        row.auth_secret = seal_secret(payload["refresh_token"], settings)
    row.config_json = cfg
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return access


def _email_from_person(person: dict[str, Any]) -> str | None:
    emails = person.get("emailAddresses") or []
    for e in emails:
        val = (e.get("value") or "").strip().lower()
        if val:
            return val
    return None


def _phone_from_person(person: dict[str, Any]) -> str | None:
    phones = person.get("phoneNumbers") or []
    for p in phones:
        val = (p.get("value") or "").strip()
        if val:
            return val
    return None


def _name_from_person(person: dict[str, Any]) -> str | None:
    names = person.get("names") or []
    if names:
        return (names[0].get("displayName") or "").strip() or None
    return None


def _org_from_person(person: dict[str, Any]) -> str | None:
    orgs = person.get("organizations") or []
    if orgs:
        return (orgs[0].get("name") or "").strip() or None
    return None


async def sync_google_contacts(
    db: AsyncSession,
    *,
    tenant_id: str,
    access_token: str,
) -> int:
    upserted = 0
    page_token: str | None = None
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0)) as client:
        while True:
            params: dict[str, Any] = {
                "personFields": "names,emailAddresses,phoneNumbers,organizations",
                "pageSize": 100,
            }
            if page_token:
                params["pageToken"] = page_token
            resp = await client.get(
                GOOGLE_PEOPLE,
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code >= 400:
                logger.warning("Google contacts sync failed: %s", resp.text[:300])
                break
            data = resp.json()
            for person in data.get("connections") or []:
                email = _email_from_person(person)
                phone = _phone_from_person(person)
                name = _name_from_person(person)
                company = _org_from_person(person)
                if not email and not phone and not name:
                    continue
                existing: Contact | None = None
                if email:
                    existing = (
                        await db.scalars(
                            select(Contact).where(
                                Contact.tenant_id == tenant_id,
                                Contact.email == email,
                            )
                        )
                    ).first()
                if existing is None and phone:
                    existing = (
                        await db.scalars(
                            select(Contact).where(
                                Contact.tenant_id == tenant_id,
                                Contact.phone_e164 == phone,
                            )
                        )
                    ).first()
                if existing is None:
                    existing = Contact(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        full_name=name,
                        email=email,
                        phone_e164=phone,
                        company=company,
                        lifecycle_status="subscriber",
                        source="google_contacts",
                    )
                    db.add(existing)
                else:
                    if name and not existing.full_name:
                        existing.full_name = name
                    if email and not existing.email:
                        existing.email = email
                    if phone and not existing.phone_e164:
                        existing.phone_e164 = phone
                    if company and not existing.company:
                        existing.company = company
                    existing.updated_at = datetime.now(timezone.utc)
                upserted += 1
            page_token = data.get("nextPageToken")
            if not page_token:
                break
    await db.commit()
    return upserted


async def sync_google_calendar(
    db: AsyncSession,
    *,
    tenant_id: str,
    access_token: str,
) -> int:
    created = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0)) as client:
        resp = await client.get(
            GOOGLE_CALENDAR,
            params={
                "maxResults": 50,
                "singleEvents": "true",
                "orderBy": "startTime",
                "timeMin": datetime.now(timezone.utc).isoformat(),
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code >= 400:
            logger.warning("Google calendar sync failed: %s", resp.text[:300])
            return 0
        data = resp.json()
        for ev in data.get("items") or []:
            google_id = ev.get("id")
            title = (ev.get("summary") or "Meeting").strip()
            start = (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get(
                "date"
            )
            end = (ev.get("end") or {}).get("dateTime") or (ev.get("end") or {}).get("date")
            if not start:
                continue
            try:
                starts_at = datetime.fromisoformat(start.replace("Z", "+00:00"))
            except ValueError:
                continue
            ends_at = None
            if end:
                try:
                    ends_at = datetime.fromisoformat(end.replace("Z", "+00:00"))
                except ValueError:
                    ends_at = None
            # Dedupe by description tag
            tag = f"google:{google_id}" if google_id else None
            existing = None
            if tag:
                existing = (
                    await db.scalars(
                        select(CalendarEvent).where(
                            CalendarEvent.tenant_id == tenant_id,
                            CalendarEvent.description == tag,
                        )
                    )
                ).first()
            if existing:
                existing.title = title
                existing.starts_at = starts_at
                existing.ends_at = ends_at
            else:
                db.add(
                    CalendarEvent(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        title=title,
                        description=tag or (ev.get("description") or None),
                        starts_at=starts_at,
                        ends_at=ends_at,
                        status="scheduled",
                    )
                )
                created += 1
    await db.commit()
    return created
