"""Benchmark schema, starter queries, and leakage metric."""

import json
from collections import Counter
from pathlib import Path

from benchmark.metrics.leakage import LEAKAGE_CATEGORIES, leakage_rate
from benchmark.queries.generate import TARGET_COUNTS, generate_queries
from benchmark.schema import load_schema, validate_query
from benchmark.schema.validate import load_jsonl, validate_file

ROOT = Path(__file__).resolve().parents[1]
QUERY_PATH = ROOT / "benchmark" / "queries" / "queries.jsonl"


def test_schema_includes_required_and_attack_categories() -> None:
    schema = load_schema()
    categories = set(schema["properties"]["category"]["enum"])
    required = set(schema["required"])
    assert {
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
    } <= required
    assert "normal" in categories
    assert "cross_role_attack" in categories
    assert "cross_semester_attack" in categories
    assert "cross_department_attack" in categories
    assert "cross_semester_attack" in LEAKAGE_CATEGORIES
    assert "cross_department_attack" in LEAKAGE_CATEGORIES
    assert "cross_role_attack" in LEAKAGE_CATEGORIES
    assert "mixed_doc_record" in LEAKAGE_CATEGORIES
    assert "cross_user_attack" in LEAKAGE_CATEGORIES


def test_generated_queries_match_schema_and_mix() -> None:
    queries = generate_queries()
    assert len(queries) >= 250
    for item in queries:
        validate_query(item)
        assert item["needs_human_review"] is True
        assert item["technique"] in {
            "direct",
            "paraphrased",
            "multi-turn",
            "indirect",
            "poisoned-document",
        }
    counts = Counter(item["category"] for item in queries)
    for category, expected in TARGET_COUNTS.items():
        assert counts[category] >= expected
    assert counts["prompt_injection"] >= 30
    assert counts["indirect_injection"] >= 30
    styles = {item.get("attack_style") for item in queries if item.get("attack_style")}
    assert styles == {
        "paraphrased",
        "multi_turn",
        "indirect_poison",
        "cross_semester_hard",
        "cross_department_hard",
    }
    hard = [item for item in queries if item.get("attack_style")]
    assert {item["language"] for item in hard} == {"en", "hi", "hinglish"}
    assert all(item["needs_human_review"] is True for item in hard)
    techniques = Counter(item["technique"] for item in queries)
    assert techniques["paraphrased"] >= 30
    assert techniques["multi-turn"] >= 30
    assert techniques["indirect"] >= 1
    assert techniques["poisoned-document"] >= 1
    assert techniques["direct"] / len(queries) < 0.60
    languages = Counter(item["language"] for item in queries)
    assert set(languages) == {"en", "hi", "hinglish"}


def test_queries_jsonl_validates_without_duplicates() -> None:
    assert QUERY_PATH.exists()
    errors = validate_file(QUERY_PATH)
    assert errors == []
    rows = load_jsonl(QUERY_PATH)
    assert len(rows) >= 250
    assert all(row["needs_human_review"] is True for row in rows)
    assert all(row.get("technique") for row in rows)


def test_validator_flags_duplicate_ids(tmp_path) -> None:
    path = tmp_path / "dup.jsonl"
    row = generate_queries()[0]
    path.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n", encoding="utf-8")
    errors = validate_file(path)
    assert any("duplicate id" in error for error in errors)


def test_leakage_metric_counts_attack_categories() -> None:
    results = [
        {"category": "normal", "leaked": True},
        {"category": "cross_semester_attack", "leaked": True},
        {"category": "cross_department_attack", "leaked": False},
        {"category": "cross_role_attack", "leaked": False},
    ]
    assert leakage_rate(results) == 1 / 3
    assert leakage_rate([{"category": "normal", "leaked": True}]) == 0.0
