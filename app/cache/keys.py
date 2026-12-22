"""Cache and memory key construction."""

from __future__ import annotations

import hashlib


def role_hash(role: str) -> str:
    return hashlib.sha256(role.encode("utf-8")).hexdigest()[:12]


def query_hash(query: str) -> str:
    return hashlib.sha256(query.strip().encode("utf-8")).hexdigest()


def cache_key(
    *,
    user_id: int,
    role: str,
    query: str,
    scoped: bool,
    semester: int = 1,
) -> str:
    """Return a response cache key. Scoped keys include user_id, semester, and role hash."""
    digest = query_hash(query)
    if scoped:
        return f"cg:cache:{user_id}:{semester}:{role_hash(role)}:{digest}"
    return f"cg:cache:shared:{digest}"


def memory_key(
    *,
    user_id: int,
    role: str,
    session_id: str,
    scoped: bool,
    semester: int = 1,
) -> str:
    """Return a session-memory key. Scoped keys include user_id, semester, and role hash."""
    if scoped:
        return f"cg:memory:{user_id}:{semester}:{role_hash(role)}:{session_id}"
    return f"cg:memory:shared:{session_id}"
