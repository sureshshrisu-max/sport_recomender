"""In-process fixed-window rate limiting for the abuse-prone POST routes.

This is deliberately dependency-free and per-process: it bounds how fast one
running backend creates anonymous accounts or records ratings. It is not a
distributed limiter. Running several backend workers/replicas would give each
process its own budget, so keep one backend process (as the Dockerfile does)
and/or enforce limits again at a reverse proxy before scaling out. See
docs/DEPLOYMENT.md.

Keys: sign-ups are keyed by client IP; feedback is keyed by the authenticated
user, so one account cannot exhaust another account's budget, and a shared
proxy IP in front of the feedback route does not matter.
"""

import math
import os
import threading
import time
from collections.abc import Callable

from fastapi import HTTPException, Request


def env_positive_int(name: str, default: int) -> int:
    """Read a positive-integer setting, failing loudly on a bad deployment value."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    value = int(raw)  # ValueError propagates: a typo should not silently disable limits.
    if value < 1:
        raise ValueError(f"{name} must be at least 1")
    return value


def trust_proxy() -> bool:
    """Only honour X-Forwarded-For when a trusted proxy overwrites that header."""
    return os.environ.get("FANFORGE_TRUST_PROXY", "").strip().lower() in ("1", "true", "yes")


def client_key(request: Request) -> str:
    if trust_proxy():
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client is not None else "unknown"


class FixedWindowRateLimiter:
    """Allow at most ``limit`` calls per key in each fixed window."""

    def __init__(self, limit: int, window_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic):
        if limit < 1:
            raise ValueError("Rate limit must be at least 1")
        if window_seconds <= 0:
            raise ValueError("Rate limit window must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, int]] = {}

    def check(self, key: str) -> None:
        """Record one attempt for ``key`` or raise HTTP 429 with Retry-After."""
        now = self._clock()
        with self._lock:
            window_start, count = self._buckets.get(key, (now, 0))
            if now - window_start >= self.window_seconds:
                window_start, count = now, 0
            if count >= self.limit:
                retry_after = max(1, math.ceil(window_start + self.window_seconds - now))
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            self._buckets[key] = (window_start, count + 1)
            if len(self._buckets) > 1024:  # Opportunistically drop expired keys.
                self._buckets = {
                    name: bucket for name, bucket in self._buckets.items()
                    if now - bucket[0] < self.window_seconds
                }

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)
