"""Simple in-process sliding-window rate limiter (M2.6).

Enough for single-worker / small deploy. Replace with Redis for multi-worker later.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def hit(self, key: str, *, limit: int, window_sec: float) -> None:
        now = time.monotonic()
        cutoff = now - window_sec
        with self._lock:
            q = self._events[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded — try again shortly",
                )
            q.append(now)


_limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    window_sec: float = 60.0,
) -> None:
    ip = client_ip(request)
    _limiter.hit(f"{bucket}:{ip}", limit=limit, window_sec=window_sec)


def reset_rate_limiter_for_tests() -> None:
    with _limiter._lock:
        _limiter._events.clear()
