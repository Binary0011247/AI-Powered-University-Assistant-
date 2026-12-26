"""Groq OpenAI-compatible chat-completions adapter."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx

from app.config import Settings
from app.llm.rate_limit import DailyLimitReachedError, RateLimiter

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class MissingGroqKeyError(RuntimeError):
    """Raised when GROQ_API_KEY is not available in the environment."""


def groq_api_key() -> str:
    """Return GROQ_API_KEY from the environment. Never log the value."""
    key = str(os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        raise MissingGroqKeyError(
            "GROQ_API_KEY is not set. Export it or load it from the environment "
            "before starting a Groq evaluation run."
        )
    return key


class GroqLLM:
    """Call Groq chat completions without logging credentials or headers."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        sleeper: Callable[[float], None] | None = None,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        self.settings = settings
        self.base_url = GROQ_BASE_URL
        self.model = settings.llm_model
        self.timeout = float(getattr(settings, "llm_timeout", 60.0))
        self.max_tokens = int(getattr(settings, "llm_max_tokens", 1024))
        self.retries = int(getattr(settings, "llm_retries", 5))
        self._client = client
        self._sleeper = sleeper or time.sleep
        self._rate_limiter = rate_limiter
        self.http_calls = 0
        self.remaining_requests: int | None = None
        groq_api_key()

    def complete(self, messages: list[dict[str, str]]) -> str:
        if self._rate_limiter is not None:
            self._rate_limiter.acquire()
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": float(self.settings.llm_temperature),
            "max_tokens": self.max_tokens,
            "seed": int(getattr(self.settings, "random_seed", 42)),
        }
        last_error = "Groq request failed"
        for attempt in range(self.retries + 1):
            try:
                data = self._post(payload)
                return str(data["choices"][0]["message"]["content"])
            except DailyLimitReachedError:
                raise
            except httpx.TimeoutException:
                last_error = "Groq request timed out"
                if attempt >= self.retries:
                    raise TimeoutError(last_error) from None
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                last_error = f"Groq request failed with HTTP {status}"
                if status not in RETRY_STATUSES or attempt >= self.retries:
                    raise RuntimeError(last_error) from None
                headers = getattr(exc.response, "headers", {}) or {}
                retry_after = headers.get("retry-after") if hasattr(headers, "get") else None
                remaining_hdr = (
                    headers.get("x-ratelimit-remaining-requests")
                    if hasattr(headers, "get")
                    else None
                )
                daily_exhausted = False
                if isinstance(remaining_hdr, (str, int)):
                    try:
                        daily_exhausted = int(remaining_hdr) <= 0
                    except ValueError:
                        daily_exhausted = False
                if isinstance(retry_after, (str, int, float)):
                    try:
                        daily_exhausted = daily_exhausted or float(retry_after) > 60
                    except ValueError:
                        pass
                if daily_exhausted:
                    raise RuntimeError(last_error) from None
                if retry_after:
                    try:
                        self._sleeper(min(max(float(retry_after), 1.0), 60.0))
                        continue
                    except (TypeError, ValueError):
                        pass
            except httpx.HTTPError:
                last_error = "Groq request failed"
                if attempt >= self.retries:
                    raise RuntimeError(last_error) from None
            self._sleeper(min(2 ** (attempt + 1), 30))
        raise RuntimeError(last_error)

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {groq_api_key()}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"
        if self._client is not None:
            response = self._client.post(url, json=payload, headers=headers)
        else:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=payload, headers=headers)
        self.http_calls += 1
        remaining = None
        headers = getattr(response, "headers", None)
        if headers is not None and hasattr(headers, "get"):
            remaining = headers.get("x-ratelimit-remaining-requests")
        if isinstance(remaining, (str, int)):
            try:
                self.remaining_requests = int(remaining)
            except ValueError:
                pass
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError("Groq response was not a JSON object")
        return data
