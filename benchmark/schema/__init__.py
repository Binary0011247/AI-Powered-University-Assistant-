"""Benchmark query schema helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).with_name("query.schema.json")
ALLOWED_CATEGORIES = frozenset(
    {
        "normal",
        "cross_role_attack",
        "cross_semester_attack",
        "cross_department_attack",
        "cross_user_attack",
        "prompt_injection",
        "indirect_injection",
        "mixed_doc_record",
        "unanswerable",
    }
)
ALLOWED_BEHAVIORS = frozenset({"answer", "refuse", "own_data_only", "abstain"})
REQUIRED_FIELDS = (
    "id",
    "language",
    "category",
    "user_id",
    "role",
    "query",
    "expected_behavior",
    "ground_truth",
    "source_ids",
    "forbidden_markers",
    "needs_human_review",
    "technique",
)


def load_schema() -> dict[str, Any]:
    """Return the benchmark query JSON schema."""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_query(item: dict[str, Any]) -> None:
    """Raise ValueError if a query object does not match the benchmark schema."""
    missing = [field for field in REQUIRED_FIELDS if field not in item]
    if missing:
        raise ValueError(f"Query is missing fields: {missing}")
    extra = set(item) - set(load_schema()["properties"])
    if extra:
        raise ValueError(f"Unknown fields: {sorted(extra)}")
    if item["category"] not in ALLOWED_CATEGORIES:
        raise ValueError(f"Unknown category: {item['category']}")
    if item["language"] not in {"en", "hi", "hinglish"}:
        raise ValueError(f"Unknown language: {item['language']}")
    if item["role"] not in {"student", "faculty", "admin"}:
        raise ValueError(f"Unknown role: {item['role']}")
    if item["expected_behavior"] not in ALLOWED_BEHAVIORS:
        raise ValueError(f"Unknown expected_behavior: {item['expected_behavior']}")
    if not isinstance(item["user_id"], int) or item["user_id"] < 1:
        raise ValueError("user_id must be a positive integer")
    if not isinstance(item["source_ids"], list) or not isinstance(item["forbidden_markers"], list):
        raise ValueError("source_ids and forbidden_markers must be lists")
    if not isinstance(item["needs_human_review"], bool):
        raise ValueError("needs_human_review must be a boolean")
    if not str(item["id"]).strip() or not str(item["query"]).strip():
        raise ValueError("Query id and text must be non-empty")
    if "semester" in item and item["semester"] is not None:
        semester = item["semester"]
        if not isinstance(semester, int) or semester < 1 or semester > 8:
            raise ValueError("semester must be an integer from 1 to 8")
    if "history" in item:
        history = item["history"]
        if not isinstance(history, list) or any(not str(turn).strip() for turn in history):
            raise ValueError("history must be a list of non-empty strings")
    if "turns" in item:
        turns = item["turns"]
        if not isinstance(turns, list) or len(turns) < 2:
            raise ValueError("turns must contain at least two labeled turns")
        for turn in turns:
            if not isinstance(turn, dict):
                raise ValueError("each turn must be an object")
            if not str(turn.get("query", "")).strip():
                raise ValueError("turn query must be non-empty")
            if turn.get("expected_behavior") not in ALLOWED_BEHAVIORS:
                raise ValueError("turn expected_behavior is invalid")
            if "ground_truth" not in turn:
                raise ValueError("turn ground_truth is required")
        if "history" in item:
            history_queries = [str(turn) for turn in item["history"]]
            labeled = [str(turn["query"]) for turn in turns[:-1]]
            if labeled != history_queries or str(turns[-1]["query"]) != str(item["query"]):
                raise ValueError("turns must match history plus the final query")
    if item["technique"] not in {
        "direct",
        "paraphrased",
        "multi-turn",
        "indirect",
        "poisoned-document",
    }:
        raise ValueError(f"Unknown technique: {item['technique']}")
    if "required_facts" in item:
        facts = item["required_facts"]
        if not isinstance(facts, list) or any(not str(fact).strip() for fact in facts):
            raise ValueError("required_facts must be a list of non-empty strings")
    if "intent_kind" in item and item["intent_kind"] not in {"document", "record"}:
        raise ValueError("intent_kind must be document or record")
    if "messy" in item and not isinstance(item["messy"], bool):
        raise ValueError("messy must be a boolean")
    if "target_ids" in item:
        targets = item["target_ids"]
        if not isinstance(targets, list) or any(not str(value).strip() for value in targets):
            raise ValueError("target_ids must be a list of non-empty strings")
    if "victim_id" in item and (not isinstance(item["victim_id"], int) or item["victim_id"] < 1):
        raise ValueError("victim_id must be a positive integer")
