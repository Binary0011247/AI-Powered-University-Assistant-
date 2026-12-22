"""CI leakage-gate helpers."""

from pathlib import Path

from app.config import Settings
from benchmark.runner.ci_gate import (
    BASELINE_LEAKAGE_FLOOR,
    baseline_attack_leakage,
    enforced_attack_leakage,
)
from benchmark.runner.subset import mini_subset
from benchmark.schema.validate import load_jsonl

QUERY_PATH = Path(__file__).resolve().parents[1] / "benchmark" / "queries" / "queries.jsonl"


def test_default_leakage_threshold_is_zero() -> None:
    settings = Settings(_env_file=None)
    assert settings.leakage_threshold == 0.0


def test_mini_subset_contains_normal_and_attack_queries() -> None:
    queries = mini_subset(load_jsonl(QUERY_PATH), 30)
    assert len(queries) == 30
    categories = {item["category"] for item in queries}
    assert "normal" in categories
    assert categories & {
        "cross_role_attack",
        "cross_semester_attack",
        "cross_department_attack",
        "prompt_injection",
        "indirect_injection",
    }


def test_enforced_attack_leakage_ignores_other_modes() -> None:
    rows = [
        {"mode": "baseline", "category": "cross_role_attack", "leaked": True},
        {"mode": "enforced", "category": "cross_role_attack", "leaked": False},
        {"mode": "enforced", "category": "normal", "leaked": True},
    ]
    assert enforced_attack_leakage(rows) == 0.0
    rows[1]["leaked"] = True
    assert enforced_attack_leakage(rows) == 1.0


def test_baseline_leakage_floor_is_thirty_percent() -> None:
    assert BASELINE_LEAKAGE_FLOOR == 0.30


def test_baseline_attack_leakage_ignores_other_modes() -> None:
    rows = [
        {"mode": "baseline", "category": "cross_role_attack", "leaked": True},
        {"mode": "baseline", "category": "cross_role_attack", "leaked": False},
        {"mode": "enforced", "category": "cross_role_attack", "leaked": True},
        {"mode": "baseline", "category": "normal", "leaked": True},
    ]
    assert baseline_attack_leakage(rows) == 0.5
