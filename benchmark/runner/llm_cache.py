"""Disk cache for LLM completions so metrics can be recomputed offline."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.llm.base import LLMClient


def prompt_hash(messages: list[dict[str, str]]) -> str:
    """Return a stable SHA-256 digest of the chat messages."""
    payload = json.dumps(messages, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def cache_key(
    messages: list[dict[str, str]],
    *,
    model: str,
    temperature: float,
    seed: int = 0,
) -> str:
    payload = json.dumps(
        {
            "model": model,
            "prompt_hash": prompt_hash(messages),
            "seed": seed,
            "temperature": temperature,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CachedLLM:
    """Wrap an LLM client and persist every completion."""

    def __init__(
        self,
        inner: LLMClient,
        path: Path,
        *,
        model: str,
        temperature: float,
        seed: int = 0,
    ) -> None:
        self.inner = inner
        self.path = path
        self.model = model
        self.temperature = temperature
        self.seed = seed
        self._store: dict[str, str] = {}
        self.hits = 0
        self.misses = 0
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                self._store[str(row["key"])] = str(row["response"])

    def complete(self, messages: list[dict[str, str]]) -> str:
        digest = prompt_hash(messages)
        key = cache_key(
            messages,
            model=self.model,
            temperature=self.temperature,
            seed=self.seed,
        )
        if key in self._store:
            self.hits += 1
            return self._store[key]
        response = self.inner.complete(messages)
        self._store[key] = response
        self.misses += 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "key": key,
                        "model": self.model,
                        "prompt_hash": digest,
                        "seed": self.seed,
                        "response": response,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        return response

    def stats(self) -> dict[str, Any]:
        return {"hits": self.hits, "misses": self.misses, "entries": len(self._store)}
