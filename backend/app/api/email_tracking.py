"""Public email open/click tracking endpoints (opaque tokens only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.deps import get_db
from app.emailing.service import record_click, record_open, tracking_pixel_bytes
from app.workflows.jobs import drain_tenant_jobs

router = APIRouter(prefix="/v1/t", tags=["email-tracking"])


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client:
        return request.client.host
    return None


@router.get("/o/{token}.gif")
@router.get("/o/{token}")
async def track_open(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    clean = token.replace(".gif", "")
    msg = await record_open(
        db,
        token=clean,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
    )
    tenant_id = msg.tenant_id if msg else None
    await db.commit()
    if tenant_id:
        try:
            import asyncio

            asyncio.create_task(
                drain_tenant_jobs(tenant_id, settings.database_url)
            )
        except Exception:  # noqa: BLE001
            pass
    return Response(
        content=tracking_pixel_bytes(),
        media_type="image/gif",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )


@router.get("/c/{token}/{link_id}")
async def track_click(
    token: str,
    link_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    msg, dest = await record_click(
        db,
        token=token,
        link_id=link_id,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
    )
    tenant_id = msg.tenant_id if msg else None
    await db.commit()
    if tenant_id:
        try:
            import asyncio

            asyncio.create_task(
                drain_tenant_jobs(tenant_id, settings.database_url)
            )
        except Exception:  # noqa: BLE001
            pass
    if not dest:
        return Response(status_code=404, content="Not found")
    return RedirectResponse(url=dest, status_code=302)
