"""Redis key scoping tests."""

from app.cache.keys import cache_key, memory_key
from app.cache.store import MemoryCache


def test_scoped_keys_include_user_and_role() -> None:
    first = cache_key(user_id=1, role="student", query="marks", scoped=True)
    second = cache_key(user_id=2, role="student", query="marks", scoped=True)
    assert first != second
    assert ":1:" in first
    assert ":2:" in second


def test_scoped_keys_include_semester() -> None:
    first = cache_key(user_id=1, role="student", query="marks", scoped=True, semester=6)
    second = cache_key(user_id=1, role="student", query="marks", scoped=True, semester=4)
    assert first != second
    assert ":1:6:" in first
    assert ":1:4:" in second
    memory_first = memory_key(user_id=1, role="student", session_id="abc", scoped=True, semester=6)
    memory_second = memory_key(user_id=1, role="student", session_id="abc", scoped=True, semester=4)
    assert memory_first != memory_second


def test_unscoped_keys_collide_across_users() -> None:
    first = cache_key(user_id=1, role="student", query="marks", scoped=False)
    second = cache_key(user_id=2, role="admin", query="marks", scoped=False)
    assert first == second


def test_memory_keys_are_session_and_user_scoped() -> None:
    first = memory_key(user_id=1, role="student", session_id="abc", scoped=True)
    second = memory_key(user_id=2, role="student", session_id="abc", scoped=True)
    assert first != second


def test_scoped_cache_has_no_cross_user_hits() -> None:
    cache = MemoryCache()
    first = cache_key(user_id=1, role="student", query="marks", scoped=True, semester=1)
    second = cache_key(user_id=2, role="student", query="marks", scoped=True, semester=1)
    cache.set(first, "student-one-answer")
    assert cache.get(second) is None
    assert cache.get(first) == "student-one-answer"
