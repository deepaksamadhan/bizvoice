"""HTTP security headers middleware (M2.6).

Pure ASGI — avoid Starlette BaseHTTPMiddleware, which can hang concurrent
requests under load (buffered body + task scheduling).
"""

from __future__ import annotations

from typing import Any

from starlette.datastructures import MutableHeaders


class SecurityHeadersMiddleware:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path") or ""
        api_no_store = path.startswith("/v1/") or path.startswith("/webhooks/")

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("x-content-type-options", "nosniff")
                headers.setdefault("x-frame-options", "DENY")
                headers.setdefault("referrer-policy", "no-referrer")
                headers.setdefault(
                    "permissions-policy",
                    "geolocation=(), microphone=(), camera=()",
                )
                if api_no_store:
                    headers.setdefault(
                        "cache-control",
                        "no-store, no-cache, must-revalidate",
                    )
            await send(message)

        await self.app(scope, receive, send_with_headers)
