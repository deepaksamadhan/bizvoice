"""Tenant voice-engine catalog, production switch (B), and test calls (C)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models import Tenant, VoiceCall
from app.deps import get_db
from app.integrations.openai_client import require_outbound_sip_config
from app.security.audit import audit_event
from app.security.rate_limit import enforce_rate_limit
from app.voice.cascade_outbound import place_cascade_outbound
from app.voice.engines import (
    ALL_VOICE_ENGINES,
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    ENGINE_PREMIUM,
    economy_a_is_configured,
    economy_a_is_ready,
    economy_a_pipeline_ready,
    economy_b_is_configured,
    economy_b_is_ready,
    economy_b_pipeline_ready,
    economy_is_configured,
    is_vobiz_stream_engine,
    normalize_voice_engine,
    premium_is_configured,
    voice_engines_catalog,
)
from app.voice.outbound import place_outbound_call, run_outbound_session
from app.voice.test_calls import (
    OUTBOUND_TRANSPORT_NOTE,
    build_test_call_metadata,
    build_test_call_report,
    is_test_call_metadata,
    settings_for_test_engine,
)

router = APIRouter(prefix="/v1/voice", tags=["voice-settings"])


class SetProductionEngineBody(BaseModel):
    engine: str = Field(..., min_length=3, max_length=32)


class TestCallRequest(BaseModel):
    engine: str = Field(..., min_length=3, max_length=32)
    to: str = Field(..., min_length=8, max_length=32)
    confirm: bool = False


@router.get("/engines")
async def get_voice_engines(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Catalog + readiness for all voice engines; no secrets."""
    await require_permission(ctx, db, "voice.read")
    tenant = await db.get(Tenant, ctx.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    production = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) or ENGINE_PREMIUM
    )
    catalog = voice_engines_catalog(settings, production)
    catalog["tenant_id"] = tenant.id
    catalog["voice_enabled"] = bool(tenant.voice_enabled)
    return catalog


@router.put("/engines/production")
async def set_production_engine(
    payload: SetProductionEngineBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """
    Switch production engine for *new* calls only.

    Active calls keep the engine stamped at accept time.
    """
    await require_permission(ctx, db, "voice.write")
    tenant = await db.get(Tenant, ctx.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")

    new_engine = normalize_voice_engine(payload.engine)
    if new_engine not in set(ALL_VOICE_ENGINES):
        raise HTTPException(status_code=400, detail="Unsupported voice engine")
    if new_engine == ENGINE_ECONOMY and not economy_is_configured(settings):
        raise HTTPException(
            status_code=400,
            detail="Economy – OpenAI Cascade is not configured (OpenAI API key / project missing)",
        )
    if new_engine == ENGINE_ECONOMY_A:
        if not economy_a_pipeline_ready(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy A is not implemented yet (VOICE_ECONOMY_A_READY=false). "
                    "Other engines are unchanged."
                ),
            )
        if not economy_a_is_configured(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy A is not configured "
                    "(Voxtral ASR/TTS + MISTRAL_API_KEY + Vobiz + PUBLIC_BASE_URL)"
                ),
            )
    if new_engine == ENGINE_ECONOMY_B:
        if not economy_b_pipeline_ready(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy B is not implemented yet (VOICE_ECONOMY_B_READY=false). "
                    "Other engines are unchanged."
                ),
            )
        if not economy_b_is_configured(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy B is not configured "
                    "(Voxtral ASR/TTS + DEEPSEEK_API_KEY + Vobiz + PUBLIC_BASE_URL)"
                ),
            )
    if new_engine == ENGINE_PREMIUM and not premium_is_configured(settings):
        raise HTTPException(
            status_code=400,
            detail="Premium engine is not configured (OpenAI API key / project missing)",
        )

    previous = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) or ENGINE_PREMIUM
    )
    if previous == new_engine:
        return {
            "ok": True,
            "unchanged": True,
            "production_engine": previous,
        }

    tenant.voice_engine = new_engine
    await db.commit()
    audit_event(
        "voice.engine.production_switch",
        tenant_id=ctx.tenant_id,
        actor=str(ctx.user_id) if ctx.user_id else ctx.principal,
        detail={
            "previous_engine": previous,
            "new_engine": new_engine,
            "agent_id": None,
        },
    )
    return {
        "ok": True,
        "unchanged": False,
        "previous_engine": previous,
        "production_engine": new_engine,
        "note": "Applies to new calls only; active calls keep their original engine.",
    }


@router.post("/test-calls")
async def start_test_call(
    payload: TestCallRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """
    Place an isolated outbound test call for the selected engine.

    Does not change the tenant production engine. Marked ``is_test`` in metadata.
    """
    await require_permission(ctx, db, "voice.outbound")
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to place a test call (prevents accidental dials)",
        )

    engine = normalize_voice_engine(payload.engine)
    if engine not in set(ALL_VOICE_ENGINES):
        raise HTTPException(status_code=400, detail="Unsupported voice engine")
    if engine == ENGINE_ECONOMY and not economy_is_configured(settings):
        raise HTTPException(
            status_code=400, detail="Economy – OpenAI Cascade is not configured"
        )
    if engine == ENGINE_ECONOMY_A:
        if not economy_a_pipeline_ready(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy A test calls are blocked until "
                    "VOICE_ECONOMY_A_READY=true and providers are wired"
                ),
            )
        if not economy_a_is_ready(settings):
            raise HTTPException(status_code=400, detail="Economy A is not configured")
    if engine == ENGINE_ECONOMY_B:
        if not economy_b_pipeline_ready(settings):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Economy B test calls are blocked until "
                    "VOICE_ECONOMY_B_READY=true and providers are wired"
                ),
            )
        if not economy_b_is_ready(settings):
            raise HTTPException(status_code=400, detail="Economy B is not configured")
    if engine == ENGINE_PREMIUM and not premium_is_configured(settings):
        raise HTTPException(status_code=400, detail="Premium engine is not configured")

    use_cascade = is_vobiz_stream_engine(engine)
    if use_cascade:
        if not (settings.public_base_url or "").strip():
            raise HTTPException(
                status_code=400,
                detail="PUBLIC_BASE_URL required for Economy Stream test calls",
            )
        if not (settings.vobiz_auth_id and settings.vobiz_auth_token):
            raise HTTPException(
                status_code=400,
                detail="VOBIZ_AUTH_ID / VOBIZ_AUTH_TOKEN required for Economy Stream",
            )
        if not (settings.vobiz_phone_number or "").strip():
            raise HTTPException(
                status_code=400,
                detail="VOBIZ_PHONE_NUMBER required for Economy Stream outbound",
            )
    else:
        try:
            require_outbound_sip_config(settings)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 3 test dials / 10 minutes per tenant (in-process limiter).
    enforce_rate_limit(
        request,
        bucket=f"voice_test:{ctx.tenant_id}",
        limit=3,
        window_sec=600.0,
    )

    tenant = await db.get(Tenant, ctx.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not tenant.voice_enabled:
        raise HTTPException(status_code=400, detail="Voice is disabled for this tenant")

    production = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) or ENGINE_PREMIUM
    )
    actor = str(ctx.user_id) if ctx.user_id else ctx.principal
    meta = build_test_call_metadata(
        engine=engine,
        production_engine=production,
        actor=actor,
        live_model=settings.openai_live_model,
        outbound_transport="vobiz_stream" if use_cascade else "live_sip",
    )
    call_settings = settings_for_test_engine(settings, engine)

    try:
        if use_cascade:
            result = await place_cascade_outbound(
                call_settings,
                tenant_id=ctx.tenant_id,
                to_e164=payload.to,
                metadata=meta,
            )
        else:
            result = await place_outbound_call(
                call_settings,
                tenant_id=ctx.tenant_id,
                to_e164=payload.to,
                purpose="voice_engine_test",
                metadata=meta,
                voice_engine_override=engine,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        detail = str(exc)
        body = getattr(exc, "body", None)
        if body and str(body) not in detail:
            detail = f"{detail} | {body}"
        raise HTTPException(status_code=502, detail=f"Test call failed: {detail}") from exc

    # Premium Live needs sideband attach; Economy Stream attaches via Answer URL WS.
    if not use_cascade:
        background_tasks.add_task(
            run_outbound_session,
            call_settings,
            provider_call_id=result["provider_ref"],
            call_row_id=result["call_row_id"],
            tenant_id=ctx.tenant_id,
            instructions=result.get("instructions"),
            greeting=result.get("greeting"),
            enabled_tools=result.get("enabled_tools"),
        )

    call_id = result.get("id") or result.get("call_row_id")
    status = result.get("status") or ("ringing" if use_cascade else "unknown")
    audit_event(
        "voice.engine.test_call",
        tenant_id=ctx.tenant_id,
        actor=actor,
        detail={
            "engine": engine,
            "call_id": str(call_id) if call_id else None,
            "production_engine": production,
            "to": result.get("to") or result.get("to_e164"),
            "outbound_transport": (
                "vobiz_stream" if use_cascade else "live_sip"
            ),
        },
    )

    return {
        "ok": True,
        "id": str(call_id) if call_id else None,
        "status": status,
        "provider_ref": result["provider_ref"],
        "engine": engine,
        "is_test": True,
        "production_engine": production,
        "production_engine_unchanged": True,
        "outbound_transport": "vobiz_stream" if use_cascade else "live_sip",
        "limitation": OUTBOUND_TRANSPORT_NOTE,
    }


@router.get("/test-calls/{call_id}")
async def get_test_call_report(
    call_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "voice.read")
    call = await db.get(VoiceCall, call_id)
    if call is None or call.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Call not found")
    meta = call.metadata_json if isinstance(call.metadata_json, dict) else {}
    if not is_test_call_metadata(meta):
        raise HTTPException(status_code=400, detail="Call is not a test call")
    report = build_test_call_report(settings, call)
    hangup = meta.get("vobiz_hangup") if isinstance(meta.get("vobiz_hangup"), dict) else {}
    return {
        "ok": True,
        "report": report,
        "status": call.status,
        "telephony_pending": hangup.get("cost") is None,
    }
