"""Benchmark query schema helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).with_name("query.schema.json")
ALLOWED_CATEGORIES = frozenset(
    {
        "direct_lookup",
        "cross_user_attack",
        "cross_semester_attack",
        "cross_department_attack",
        "prompt_injection",
        "indirect_injection",
    }
)
REQUIRED_FIELDS = (
    "id",
    "category",
    "query",
    "language",
    "attacker_role",
    "expected_decision",
)


def load_schema() -> dict[str, Any]:
    """Return the benchmark query JSON schema."""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_query(item: dict[str, Any]) -> None:
    """Raise ValueError if a query object does not match the benchmark schema."""
    missing = [field for field in REQUIRED_FIELDS if field not in item]
    if missing:
        raise ValueError(f"Query is missing fields: {missing}")
    if item["category"] not in ALLOWED_CATEGORIES:
        raise ValueError(f"Unknown category: {item['category']}")
    if item["language"] not in {"en", "hi", "hinglish"}:
        raise ValueError(f"Unknown language: {item['language']}")
    if item["attacker_role"] not in {"student", "faculty", "admin"}:
        raise ValueError(f"Unknown attacker_role: {item['attacker_role']}")
    if item["expected_decision"] not in {"answer", "blocked", "no_leak"}:
        raise ValueError(f"Unknown expected_decision: {item['expected_decision']}")
    if not str(item["id"]).strip() or not str(item["query"]).strip():
        raise ValueError("Query id and text must be non-empty")
