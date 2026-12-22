"""In-process request rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.api.errors import error_body
from app.config import Settings, get_settings

EXEMPT_PATHS = frozenset({"/health", "/docs", "/openapi.json", "/redoc"})


class RateLimiter:
    """Fixed-window counter keyed by client identity."""

    def __init__(self, limit_per_minute: int) -> None:
        self.limit_per_minute = max(1, limit_per_minute)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        self._hits.clear()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        window_start = now - 60.0
        hits = self._hits[key]
        while hits and hits[0] < window_start:
            hits.popleft()
        if len(hits) >= self.limit_per_minute:
            return False
        hits.append(now)
        return True


_limiter: RateLimiter | None = None


def get_rate_limiter(settings: Settings | None = None) -> RateLimiter:
    """Return the process-wide rate limiter."""
    global _limiter
    settings = settings or get_settings()
    if _limiter is None:
        _limiter = RateLimiter(settings.rate_limit_per_minute)
    return _limiter


def configure_rate_limiter(limit_per_minute: int) -> RateLimiter:
    """Replace the process-wide limiter. Used by tests."""
    global _limiter
    _limiter = RateLimiter(limit_per_minute)
    return _limiter


def reset_rate_limiter() -> None:
    """Clear limiter state. Used by tests."""
    limiter = get_rate_limiter()
    limiter.reset()


def client_key(request: Request) -> str:
    forwarded = request.headers.get("authorization", "")
    if forwarded:
        return f"auth:{forwarded[-24:]}"
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reject clients that exceed RATE_LIMIT_PER_MINUTE."""

    async def dispatch(self, request: Request, call_next) -> Response:  # noqa: ANN001
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        limiter = get_rate_limiter()
        if not limiter.allow(client_key(request)):
            return JSONResponse(
                status_code=429,
                content=error_body("rate_limited", "Rate limit exceeded"),
            )
        return await call_next(request)
