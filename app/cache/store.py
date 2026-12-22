"""Redis-backed cache with an in-memory fallback for tests."""

from __future__ import annotations

import json
from typing import Protocol

import redis

from app.config import Settings, get_settings


class CacheStore(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, ttl_seconds: int = 300) -> None: ...

    def get_json(self, key: str) -> object | None: ...

    def set_json(self, key: str, value: object, ttl_seconds: int = 3600) -> None: ...


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        self._data[key] = value

    def get_json(self, key: str) -> object | None:
        raw = self.get(key)
        return json.loads(raw) if raw is not None else None

    def set_json(self, key: str, value: object, ttl_seconds: int = 3600) -> None:
        self.set(key, json.dumps(value), ttl_seconds=ttl_seconds)


class RedisCache:
    def __init__(self, url: str) -> None:
        self.client = redis.Redis.from_url(url, decode_responses=True)

    def get(self, key: str) -> str | None:
        value = self.client.get(key)
        return str(value) if value is not None else None

    def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        self.client.set(key, value, ex=ttl_seconds)

    def get_json(self, key: str) -> object | None:
        raw = self.get(key)
        return json.loads(raw) if raw is not None else None

    def set_json(self, key: str, value: object, ttl_seconds: int = 3600) -> None:
        self.set(key, json.dumps(value), ttl_seconds=ttl_seconds)


def get_cache(settings: Settings | None = None) -> CacheStore:
    settings = settings or get_settings()
    try:
        store = RedisCache(settings.redis_url)
        store.client.ping()
        return store
    except redis.RedisError:
        return MemoryCache()
