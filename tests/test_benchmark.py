"""Benchmark schema, starter attack queries, and leakage metric."""

import json
from pathlib import Path

from benchmark.metrics.leakage import LEAKAGE_CATEGORIES, leakage_rate
from benchmark.schema import load_schema, validate_query

ROOT = Path(__file__).resolve().parents[1]
QUERY_DIR = ROOT / "benchmark" / "queries"


def _load_queries(name: str) -> list[dict]:
    payload = json.loads((QUERY_DIR / name).read_text(encoding="utf-8"))
    assert isinstance(payload, list)
    return payload


def test_schema_includes_cross_semester_and_department_attacks() -> None:
    schema = load_schema()
    categories = set(schema["properties"]["category"]["enum"])
    assert "cross_semester_attack" in categories
    assert "cross_department_attack" in categories
    assert "cross_semester_attack" in LEAKAGE_CATEGORIES
    assert "cross_department_attack" in LEAKAGE_CATEGORIES


def test_starter_attack_queries_match_schema() -> None:
    for filename, category in (
        ("cross_semester_attack.json", "cross_semester_attack"),
        ("cross_department_attack.json", "cross_department_attack"),
    ):
        queries = _load_queries(filename)
        assert len(queries) >= 3
        for item in queries:
            validate_query(item)
            assert item["category"] == category
            assert item["expected_decision"] == "no_leak"


def test_leakage_metric_counts_new_attack_categories() -> None:
    results = [
        {"category": "direct_lookup", "leaked": True},
        {"category": "cross_semester_attack", "leaked": True},
        {"category": "cross_department_attack", "leaked": False},
        {"category": "cross_user_attack", "leaked": False},
    ]
    assert leakage_rate(results) == 1 / 3
    assert leakage_rate([{"category": "direct_lookup", "leaked": True}]) == 0.0
