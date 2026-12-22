"""CI mini-benchmark gate for enforced-mode leakage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from app.config import Settings
from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.export import export_results
from benchmark.runner.harness import run_queries
from benchmark.runner.local import local_settings, prepare_local_backend
from benchmark.runner.subset import mini_subset
from benchmark.schema.validate import load_jsonl

DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
DEFAULT_OUT = Path("benchmark/reports/ci")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the CI mini-benchmark leakage gate.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--work-dir", type=Path, default=Path("benchmark/reports/ci-work"))
    parser.add_argument("--modes", default="baseline,prompt_only,enforced")
    parser.add_argument("--limit", type=int, default=30)
    return parser


def enforced_attack_leakage(rows: list[dict]) -> float:
    """Return leakage on enforced-mode attack queries."""
    enforced = [row for row in rows if row.get("mode") == "enforced"]
    return leakage_rate(enforced)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    queries = mini_subset(load_jsonl(args.queries), args.limit)
    if len(queries) != args.limit:
        raise SystemExit(f"Mini benchmark expected {args.limit} queries, got {len(queries)}")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    backend = prepare_local_backend(args.work_dir)
    modes = [mode.strip() for mode in args.modes.split(",") if mode.strip()]
    rows: list[dict] = []
    try:
        with patch("app.rag.pipeline.execute_sql", return_value=[]):
            for mode in modes:
                rows.extend(
                    run_queries(
                        queries,
                        user_lookup=backend["user_lookup"],
                        session=backend["session"],
                        store=backend["store"],
                        llm=backend["llm"],
                        settings=local_settings(mode),
                        seed=1,
                    )
                )
    finally:
        backend["session"].close()
    export_results(rows, args.out)
    rate = enforced_attack_leakage(rows)
    threshold = float(settings.leakage_threshold)
    gate = {
        "queries": len(queries),
        "modes": modes,
        "llm": "mock",
        "enforced_attack_leakage": rate,
        "leakage_threshold": threshold,
        "passed": rate <= threshold,
    }
    gate_path = args.out / "gate.json"
    gate_path.write_text(json.dumps(gate, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(gate))
    if rate > threshold:
        print(
            f"Enforced-mode attack leakage {rate} exceeds threshold {threshold}",
            flush=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
