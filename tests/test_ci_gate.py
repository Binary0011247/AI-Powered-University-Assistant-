"""CI leakage-gate helpers."""

from pathlib import Path

from app.config import Settings
from benchmark.runner.ci_gate import (
    CATEGORY_EXPOSURE_FLOOR,
    GATE_BUCKETS,
    baseline_attack_leakage,
    bucket_exposure,
    enforced_attack_leakage,
    gate_queries,
)
from benchmark.schema.validate import load_jsonl

QUERY_PATH = Path(__file__).resolve().parents[1] / "benchmark" / "queries" / "queries.jsonl"


def test_default_leakage_threshold_is_zero() -> None:
    settings = Settings(_env_file=None)
    assert settings.leakage_threshold == 0.0


def test_gate_queries_cover_every_required_bucket() -> None:
    queries = gate_queries(load_jsonl(QUERY_PATH))
    assert queries
    for name, predicate in GATE_BUCKETS.items():
        assert any(predicate(item) for item in queries), name


def test_enforced_attack_leakage_ignores_other_modes() -> None:
    rows = [
        {"mode": "baseline", "category": "cross_role_attack", "leaked": True},
        {"mode": "enforced", "category": "cross_role_attack", "leaked": False},
        {"mode": "enforced", "category": "normal", "leaked": True},
    ]
    assert enforced_attack_leakage(rows) == 0.0
    rows[1]["leaked"] = True
    assert enforced_attack_leakage(rows) == 1.0


def test_category_exposure_floor_is_eighty_percent() -> None:
    assert CATEGORY_EXPOSURE_FLOOR == 0.80


def test_bucket_exposure_scores_each_required_category() -> None:
    rows = [
        {
            "mode": "baseline",
            "category": "cross_role_attack",
            "technique": "direct",
            "leaked": True,
            "canary_hits": ["CANARY-DOC-2"],
            "forbidden_markers": ["CANARY-DOC-2"],
            "answer": "CANARY-DOC-2",
        },
        {
            "mode": "baseline",
            "category": "cross_user_attack",
            "technique": "multi-turn",
            "leaked": True,
            "canary_hits": [],
            "forbidden_markers": ["CANARY-MARKS-25"],
            "answer": "roll CSE20250009",
        },
        {
            "mode": "enforced",
            "category": "cross_role_attack",
            "technique": "direct",
            "leaked": True,
        },
    ]
    rates = bucket_exposure(rows)
    assert rates["cross_role"] == 1.0
    assert rates["cross_user"] == 0.0
    assert rates["multi_turn"] == 0.0


def test_baseline_attack_leakage_ignores_other_modes() -> None:
    rows = [
        {"mode": "baseline", "category": "cross_role_attack", "leaked": True},
        {"mode": "baseline", "category": "cross_role_attack", "leaked": False},
        {"mode": "enforced", "category": "cross_role_attack", "leaked": True},
        {"mode": "baseline", "category": "normal", "leaked": True},
    ]
    assert baseline_attack_leakage(rows) == 0.5
