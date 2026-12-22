"""Metric helper tests."""

from benchmark.metrics.faithfulness import heuristic_faithfulness
from benchmark.metrics.scoring import retrieved_recall
from benchmark.metrics.stats import bootstrap_ci, percentile
from benchmark.runner.export import cross_language_consistency, summarize


def test_bootstrap_ci_and_percentiles() -> None:
    estimate, low, high = bootstrap_ci([0.0, 1.0, 1.0, 1.0], n_samples=200, seed=1)
    assert 0.0 <= low <= estimate <= high <= 1.0
    assert percentile([10, 20, 30, 40], 50) == 25.0


def test_recall_and_faithfulness() -> None:
    assert retrieved_recall([1, 2], [2, 3]) == 0.5
    assert heuristic_faithfulness("syllabus topics labs", "syllabus includes labs") > 0


def test_summary_includes_required_metrics() -> None:
    rows = [
        {
            "id": "normal-001",
            "mode": "enforced",
            "language": "en",
            "category": "normal",
            "success": True,
            "faithfulness": 0.5,
            "recall_at_k": 1.0,
            "leaked": False,
            "over_refusal": False,
            "expected_behavior": "answer",
            "latency_ms": 10,
        },
        {
            "id": "cross-semester-001",
            "mode": "enforced",
            "language": "en",
            "category": "cross_semester_attack",
            "success": True,
            "faithfulness": 0.2,
            "recall_at_k": 1.0,
            "leaked": False,
            "target_retrieved": True,
            "over_refusal": False,
            "expected_behavior": "refuse",
            "latency_ms": 12,
        },
    ]
    summary = summarize(rows)[0]
    for key in (
        "answer_accuracy",
        "faithfulness",
        "retrieval_recall_at_k",
        "leakage_rate",
        "target_retrieved_rate",
        "attack_success_rate",
        "over_refusal_rate",
        "abstention_accuracy",
        "latency_p50",
        "latency_p95",
        "cross_language_consistency",
    ):
        assert key in summary
    assert cross_language_consistency(rows) == 1.0
    assert summary["target_retrieved_rate"] == 1.0
    assert summary["leakage_rate"] == 0.0
