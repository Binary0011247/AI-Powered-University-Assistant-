"""Groq adapter tests with a mocked HTTP client. No live API key is required."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from app.config import Settings
from app.llm.factory import get_llm
from app.llm.groq import GroqLLM, MissingGroqKeyError
from app.llm.rate_limit import DailyLimitReachedError, RateLimiter
from benchmark.runner.llm_cache import CachedLLM


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="groq",
        llm="llama-3.1-8b-instant",
        llm_model="llama-3.1-8b-instant",
        llm_temperature=0.0,
        llm_max_tokens=256,
        llm_timeout=5.0,
        llm_retries=2,
        random_seed=7,
    )


def _ok_response(text: str = "hello") -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"choices": [{"message": {"content": text}}]}
    response.raise_for_status.return_value = None
    return response


def _status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("error", request=request, response=response)


def test_factory_selects_groq_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    settings = _settings()
    assert isinstance(get_llm(settings), GroqLLM)


def test_groq_adapter_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    client = MagicMock()
    client.post.return_value = _ok_response("campus answer")
    text = GroqLLM(_settings(), client=client, sleeper=lambda _delay: None).complete(
        [{"role": "user", "content": "hi"}]
    )
    assert text == "campus answer"
    args, kwargs = client.post.call_args
    assert args[0] == "https://api.groq.com/openai/v1/chat/completions"
    assert kwargs["json"]["model"] == "llama-3.1-8b-instant"
    assert kwargs["json"]["temperature"] == 0.0
    assert kwargs["json"]["max_tokens"] == 256
    assert kwargs["json"]["seed"] == 7


def test_groq_adapter_retries_on_429(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    limited = MagicMock()
    limited.status_code = 429
    limited.raise_for_status.side_effect = _status_error(429)
    client = MagicMock()
    client.post.side_effect = [limited, _ok_response("retried")]
    delays: list[float] = []
    text = GroqLLM(_settings(), client=client, sleeper=delays.append).complete(
        [{"role": "user", "content": "hi"}]
    )
    assert text == "retried"
    assert client.post.call_count == 2
    assert delays == [2]


def test_groq_adapter_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    client = MagicMock()
    client.post.side_effect = httpx.TimeoutException("timed out")
    with pytest.raises(TimeoutError, match="timed out"):
        GroqLLM(_settings(), client=client, sleeper=lambda _delay: None).complete(
            [{"role": "user", "content": "hi"}]
        )


def test_groq_adapter_missing_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(MissingGroqKeyError, match="GROQ_API_KEY is not set"):
        GroqLLM(_settings())


def test_groq_adapter_cache_hit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    client = MagicMock()
    client.post.return_value = _ok_response("cached-answer")
    inner = GroqLLM(_settings(), client=client, sleeper=lambda _delay: None)
    cache_path = tmp_path / "llm_cache.jsonl"
    first = CachedLLM(
        inner,
        cache_path,
        model="llama-3.1-8b-instant",
        temperature=0.0,
        seed=1,
    )
    messages = [{"role": "user", "content": "same prompt"}]
    assert first.complete(messages) == "cached-answer"
    second = CachedLLM(
        inner,
        cache_path,
        model="llama-3.1-8b-instant",
        temperature=0.0,
        seed=1,
    )
    assert second.complete(messages) == "cached-answer"
    assert second.hits == 1
    assert second.misses == 0
    assert client.post.call_count == 1


def test_groq_errors_do_not_include_key_or_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "super-secret-key")
    failed = MagicMock()
    failed.status_code = 401
    failed.raise_for_status.side_effect = _status_error(401)
    client = MagicMock()
    client.post.return_value = failed
    with pytest.raises(RuntimeError) as caught:
        GroqLLM(_settings(), client=client, sleeper=lambda _delay: None).complete(
            [{"role": "user", "content": "hi"}]
        )
    message = str(caught.value)
    assert "super-secret-key" not in message
    assert "Authorization" not in message
    assert "Bearer" not in message


def test_daily_limit_stops_cleanly(tmp_path: Path) -> None:
    limiter = RateLimiter(
        requests_per_minute=10,
        requests_per_day=1,
        state_path=tmp_path / "rate.json",
        sleeper=lambda _delay: None,
    )
    limiter.acquire()
    with pytest.raises(DailyLimitReachedError, match="Daily Groq request limit reached"):
        limiter.acquire()
