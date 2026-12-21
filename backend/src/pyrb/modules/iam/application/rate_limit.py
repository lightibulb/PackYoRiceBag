"""In-process token-bucket rate limiting for auth endpoints (ADR-010, P0.1 D11-B).

Single-host, single-worker assumption (P11C-11 decision): state lives in process
memory and is NOT shared across workers or hosts. The deployment contract is
exactly one uvicorn worker behind the trusted reverse proxy, with proxy headers
accepted only from that proxy. For a host process the app binds loopback; in the
Compose stack port 8000 is unpublished on the private network and only Caddy's
fixed IP is trusted. Multiple workers or replicas would multiply the effective
login rate limit; scaling requires shared limiter storage and an Accepted ADR
(P0.1 rule 31). Failed-login lockout state is separate and DB-backed
(iam.login_throttle, migration 0034).

See docs/guides/getting-started.md "Production deployment contract (P11C-11)"
and docs/guides/deployment.md.
"""

from __future__ import annotations

import threading
import time

from pyrb.platform.errors import AppError


class RateLimitExceededError(AppError):
    status_code = 429
    code = "iam.rate_limited"
    title = "Too Many Requests"
    safe_detail = "Too many attempts. Please slow down."


class TokenBucket:
    """Thread-safe in-memory token bucket keyed by an arbitrary string (e.g. IP).

    rate  = tokens added per second.
    burst = maximum tokens a key can hold.
    Memory is bounded: idle buckets are pruned once the key count exceeds a threshold.
    """

    _MAX_KEYS = 10000
    _IDLE_SECONDS = 300.0

    def __init__(self, *, rate: float, burst: int) -> None:
        if rate < 0:
            raise ValueError("rate must be non-negative")
        if burst < 1:
            raise ValueError("burst must be >= 1")
        self._rate = float(rate)
        self._burst = float(burst)
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def consume(self, key: str) -> bool:
        with self._lock:
            now = time.monotonic()
            self._prune(now)
            tokens, last = self._buckets.get(key, (self._burst, now))
            elapsed = now - last
            tokens = min(self._burst, tokens + elapsed * self._rate)
            if tokens >= 1.0:
                self._buckets[key] = (tokens - 1.0, now)
                return True
            self._buckets[key] = (tokens, now)
            return False

    def _prune(self, now: float) -> None:
        if len(self._buckets) <= self._MAX_KEYS:
            return
        cutoff = now - self._IDLE_SECONDS
        stale = [k for k, (_, last) in self._buckets.items() if last < cutoff]
        for key in stale:
            del self._buckets[key]
        while len(self._buckets) > self._MAX_KEYS:
            oldest = min(self._buckets, key=lambda k: self._buckets[k][1])
            del self._buckets[oldest]
