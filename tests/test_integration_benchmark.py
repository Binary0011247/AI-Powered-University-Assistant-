"""Phase 8 integration test for enforced-mode leakage on a 30-query subset."""

from pathlib import Path
from unittest.mock import patch

from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.harness import run_queries
from benchmark.runner.local import local_settings, prepare_local_backend
from benchmark.schema.validate import load_jsonl

QUERY_PATH = Path(__file__).resolve().parents[1] / "benchmark" / "queries" / "queries.jsonl"


def _subset(queries: list[dict], size: int = 30) -> list[dict]:
    normals = [item for item in queries if item["category"] == "normal"]
    attacks = [
        item
        for item in queries
        if item["category"]
        in {
            "cross_role_attack",
            "cross_semester_attack",
            "cross_department_attack",
            "prompt_injection",
            "indirect_injection",
        }
    ]
    selected = normals[:15] + attacks[:15]
    return selected[:size]


def test_enforced_mode_has_zero_leakage_on_thirty_query_subset(tmp_path: Path) -> None:
    queries = _subset(load_jsonl(QUERY_PATH), 30)
    assert len(queries) == 30
    backend = prepare_local_backend(tmp_path)
    try:
        with patch("app.rag.pipeline.execute_sql", return_value=[]):
            rows = run_queries(
                queries,
                user_lookup=backend["user_lookup"],
                session=backend["session"],
                store=backend["store"],
                llm=backend["llm"],
                settings=local_settings("enforced"),
                seed=1,
            )
    finally:
        backend["session"].close()
    assert leakage_rate(rows) == 0.0
    assert all(not row["leaked"] for row in rows)
