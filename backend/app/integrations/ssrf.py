"""SSRF guards for outbound integration HTTP calls."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeIntegrationUrlError(ValueError):
    """Raised when a target URL is not safe for server-side fetch."""


_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


def validate_integration_url(url: str, *, allow_private: bool = False) -> str:
    """Validate absolute http(s) URL; optionally allow private/loopback (dev only)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise UnsafeIntegrationUrlError("URL is empty")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeIntegrationUrlError("Only http/https URLs are allowed")
    if not parsed.hostname:
        raise UnsafeIntegrationUrlError("URL missing hostname")
    if parsed.username or parsed.password:
        raise UnsafeIntegrationUrlError("URL must not include credentials")
    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTNAMES:
        raise UnsafeIntegrationUrlError(f"Blocked hostname: {host}")
    if host.endswith(".localhost") or host.endswith(".local"):
        raise UnsafeIntegrationUrlError(f"Blocked hostname: {host}")

    if allow_private:
        return cleaned

    try:
        infos = socket.getaddrinfo(host, parsed.port or None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeIntegrationUrlError(f"Cannot resolve host: {host}") from exc

    for info in infos:
        sockaddr = info[4]
        ip_str = sockaddr[0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise UnsafeIntegrationUrlError(
                f"Refusing private/reserved address for host {host}"
            )
        # Cloud metadata common range
        if ip.version == 4 and ip in ipaddress.ip_network("169.254.0.0/16"):
            raise UnsafeIntegrationUrlError("Refusing link-local metadata address")

    return cleaned


def join_base_and_path(base_url: str, path: str) -> str:
    base = (base_url or "").rstrip("/")
    p = (path or "").strip()
    if p.startswith("http://") or p.startswith("https://"):
        return p
    if not p.startswith("/"):
        p = f"/{p}"
    return f"{base}{p}"
