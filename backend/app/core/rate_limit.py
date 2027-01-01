"""Per-address request limits, kept in memory.

A small guard for a public deployment: it slows password guessing (every login attempt costs
an Argon2 hash) and stops one visitor from flooding the API. Counters live in this process,
which is enough for the single backend instance; several instances would need Redis.
"""

import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, status
from starlette.requests import HTTPConnection

WINDOW_S = 60.0


class RateLimiter:
    """Sliding window: at most ``limit`` hits per address per minute. 0 switches it off."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._next_sweep = clock() + WINDOW_S

    def retry_after(self, key: str) -> int | None:
        """Count one hit. Returns None when allowed, otherwise the seconds to wait."""
        if self._limit <= 0:
            return None
        now = self._clock()
        self._sweep(now)
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - WINDOW_S:
            hits.popleft()
        if len(hits) >= self._limit:
            return max(1, round(hits[0] + WINDOW_S - now))
        hits.append(now)
        return None

    def _sweep(self, now: float) -> None:
        """Once per window, forget addresses that went quiet, so memory stays bounded."""
        if now < self._next_sweep:
            return
        self._next_sweep = now + WINDOW_S
        self._hits = {k: h for k, h in self._hits.items() if h and h[-1] > now - WINDOW_S}


def _check(limiter: RateLimiter, conn: HTTPConnection) -> None:
    # Behind the reverse proxy uvicorn fills this in from X-Forwarded-For
    # (see FORWARDED_ALLOW_IPS in docker-compose.prod.yml).
    address = conn.client.host if conn.client else "unknown"
    wait = limiter.retry_after(address)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many requests, try again in {wait} s",
            headers={"Retry-After": str(wait)},
        )


async def limit_login(conn: HTTPConnection) -> None:
    _check(conn.app.state.login_limiter, conn)


async def limit_api(conn: HTTPConnection) -> None:
    _check(conn.app.state.api_limiter, conn)
