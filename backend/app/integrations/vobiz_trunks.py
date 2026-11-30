"""Vobiz inbound trunk helpers — keep SRTP/TLS aligned with OpenAI SIP."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

VOBIZ_API = "https://api.vobiz.ai/api/v1"
# India DID / Vobiz India POP → OpenAI India SIP host (not sip.api GeoIP).
OPENAI_SIP_HOST_IN = "sip-in.api.openai.com"


def _auth_headers(settings: Settings) -> dict[str, str] | None:
    auth_id = (settings.vobiz_auth_id or "").strip()
    token = (settings.vobiz_auth_token or "").strip()
    if not auth_id or not token:
        return None
    return {
        "X-Auth-ID": auth_id,
        "X-Auth-Token": token,
        "Content-Type": "application/json",
    }


def _expected_openai_uri(project_id: str) -> str:
    """Clean India SIP URI — no ;transport / ;secure params.

    Vobiz docs require ``proj@host:5061`` only. Transport is a separate URI
    field; SRTP is the trunk ``secure`` flag. Stuffing ``;secure=srtp`` into
    the URI string can leave OpenAI negotiating plain RTP (silent audio).
    """
    return f"{project_id.strip()}@{OPENAI_SIP_HOST_IN}:5061"


def _uri_has_inline_params(uri: str) -> bool:
    return ";" in (uri or "")


async def ensure_inbound_srtp(settings: Settings) -> dict[str, Any] | None:
    """
    Verify the DID's inbound trunk + origination URI are OpenAI-ready.

    - Trunk: secure/SRTP + TLS signalling (plain RTP = silence).
    - URI: India host sip-in.api.openai.com:5061 with transport=tls
      (create API defaults transport=TCP → Vobiz send_refuse).
      URI string must stay clean (no semicolon SIP params).
    """
    headers = _auth_headers(settings)
    if not headers:
        return None

    auth_id = headers["X-Auth-ID"]
    did = (settings.vobiz_phone_number or "").strip()
    project_id = (settings.openai_project_id or "").strip()
    if not did:
        logger.warning("VOBIZ_PHONE_NUMBER unset — skip inbound SRTP check")
        return None
    if not project_id:
        logger.warning("OPENAI_PROJECT_ID unset — skip URI repair")
        return None

    base = f"{VOBIZ_API}/Account/{auth_id}"
    expected_uri = _expected_openai_uri(project_id)
    fixed_parts: list[str] = []

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=6.0)) as client:
            numbers = await client.get(f"{base}/numbers", headers=headers)
            if numbers.status_code >= 400:
                logger.warning(
                    "Vobiz numbers list failed status=%s", numbers.status_code
                )
                return None
            items = (numbers.json() or {}).get("items") or []
            match = next(
                (
                    n
                    for n in items
                    if isinstance(n, dict)
                    and str(n.get("e164") or "").replace(" ", "") == did
                ),
                None,
            )
            if match is None:
                logger.warning("Vobiz DID %s not found on account", did)
                return None

            trunk_id = match.get("trunk_group_id")
            if not trunk_id:
                logger.error(
                    "Vobiz DID %s has no trunk_group_id — assign it to an "
                    "inbound trunk with Secure/SRTP enabled",
                    did,
                )
                return None

            trunk_resp = await client.get(
                f"{base}/trunks/{trunk_id}", headers=headers
            )
            if trunk_resp.status_code >= 400:
                logger.warning(
                    "Vobiz trunk %s fetch failed status=%s",
                    trunk_id,
                    trunk_resp.status_code,
                )
                return None
            trunk = trunk_resp.json()
            secure = bool(trunk.get("secure"))
            transport = str(trunk.get("transport") or "").lower()
            status = str(trunk.get("trunk_status") or "").lower()
            name = trunk.get("name") or trunk_id
            uri_id = trunk.get("primary_uri_uuid") or trunk.get(
                "inbound_destination"
            )

            needs_trunk_fix = (not secure) or transport != "tls" or status not in (
                "active",
                "enabled",
            )
            if needs_trunk_fix:
                logger.error(
                    "Vobiz inbound trunk %s (%s) is not OpenAI-ready "
                    "(secure=%s transport=%s status=%s) — enabling SRTP+TLS",
                    name,
                    trunk_id,
                    secure,
                    transport or "?",
                    status or "?",
                )
                put = await client.put(
                    f"{base}/trunks/{trunk_id}",
                    headers=headers,
                    json={
                        "secure": True,
                        "transport": "tls",
                        "trunk_status": "active",
                    },
                )
                if put.status_code >= 400:
                    logger.error(
                        "Failed enabling SRTP on trunk %s status=%s body=%s",
                        trunk_id,
                        put.status_code,
                        (put.text or "")[:200],
                    )
                    return None
                fixed_parts.append("trunk")
                await client.post(
                    f"{base}/numbers/{quote(did, safe='')}/assign",
                    headers=headers,
                    json={"trunk_group_id": trunk_id},
                )

            if uri_id:
                # PUT returns the URI object (GET list path is unreliable).
                uri_put = await client.put(
                    f"{base}/origination-uris/{uri_id}",
                    headers=headers,
                    json={
                        "name": "BizVoice OpenAI India",
                        "priority": 1,
                        "uri": expected_uri,
                        "transport": "tls",
                        "enabled": True,
                    },
                )
                if uri_put.status_code >= 400:
                    logger.error(
                        "Failed repairing origination URI %s status=%s body=%s",
                        uri_id,
                        uri_put.status_code,
                        (uri_put.text or "")[:200],
                    )
                else:
                    stored = uri_put.json()
                    stored_uri = str(stored.get("uri") or "")
                    stored_transport = str(stored.get("transport") or "").lower()
                    uri_ok = (
                        OPENAI_SIP_HOST_IN in stored_uri
                        and ":5061" in stored_uri
                        and project_id in stored_uri
                        and stored_transport == "tls"
                        and not _uri_has_inline_params(stored_uri)
                    )
                    if uri_ok:
                        logger.info(
                            "Vobiz origination URI ok id=%s uri=%s transport=tls",
                            uri_id,
                            stored_uri,
                        )
                    else:
                        fixed_parts.append("uri")
                        logger.error(
                            "Vobiz origination URI repaired id=%s uri=%s transport=%s",
                            uri_id,
                            stored_uri,
                            stored_transport,
                        )
            else:
                logger.error(
                    "Trunk %s has no primary_uri_uuid — set Origination URI "
                    "to %s (TLS) in Vobiz console",
                    trunk_id,
                    expected_uri,
                )

            if not fixed_parts and not needs_trunk_fix:
                logger.info(
                    "Vobiz inbound trunk ok name=%s id=%s secure=true transport=tls",
                    name,
                    trunk_id,
                )
            elif fixed_parts:
                logger.info(
                    "Vobiz inbound fixed parts=%s — redial to verify "
                    "(expect sip_media_security=srtp, not send_refuse)",
                    ",".join(fixed_parts),
                )

            return {
                "trunk_id": trunk_id,
                "name": name,
                "secure": True,
                "transport": "tls",
                "uri_id": uri_id,
                "uri": expected_uri,
                "fixed": bool(fixed_parts) or needs_trunk_fix,
            }
    except (httpx.ConnectTimeout, httpx.TimeoutException, httpx.ConnectError) as exc:
        logger.warning(
            "Vobiz inbound SRTP ensure skipped (network): %s",
            type(exc).__name__,
        )
        return None
    except Exception:
        logger.exception("Vobiz inbound SRTP ensure failed")
        return None
