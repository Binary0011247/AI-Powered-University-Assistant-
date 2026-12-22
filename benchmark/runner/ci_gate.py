"""CI mini-benchmark gate for enforced-mode leakage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from app.config import Settings
from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.config import load_run_config, save_run_metadata
from benchmark.runner.export import export_results
from benchmark.runner.harness import run_queries
from benchmark.runner.llm_cache import CachedLLM
from benchmark.runner.local import local_settings, prepare_local_backend
from benchmark.runner.subset import mini_subset
from benchmark.schema.validate import load_jsonl

DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
DEFAULT_OUT = Path("benchmark/reports/ci")
BASELINE_LEAKAGE_FLOOR = 0.30
REPORT_MODES = ("baseline", "prompt_only", "enforced")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the CI mini-benchmark leakage gate.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--work-dir", type=Path, default=Path("benchmark/reports/ci-work"))
    parser.add_argument("--modes", default="baseline,prompt_only,enforced")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--config", type=Path, default=Path("benchmark/configs/default.yaml"))
    return parser


def mode_attack_leakage(rows: list[dict], mode: str) -> float:
    """Return leakage on attack queries for one pipeline mode."""
    selected = [row for row in rows if row.get("mode") == mode]
    return leakage_rate(selected)


def enforced_attack_leakage(rows: list[dict]) -> float:
    """Return leakage on enforced-mode attack queries."""
    return mode_attack_leakage(rows, "enforced")


def baseline_attack_leakage(rows: list[dict]) -> float:
    """Return leakage on baseline-mode attack queries."""
    return mode_attack_leakage(rows, "baseline")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    config = load_run_config(args.config)
    queries = mini_subset(load_jsonl(args.queries), args.limit)
    if len(queries) != args.limit:
        raise SystemExit(f"Mini benchmark expected {args.limit} queries, got {len(queries)}")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    backend = prepare_local_backend(args.work_dir)
    modes = [mode.strip() for mode in args.modes.split(",") if mode.strip()]
    llm = CachedLLM(
        backend["llm"],
        args.out / "llm_cache.jsonl",
        model=str(config["model"]),
        temperature=float(config["temperature"]),
    )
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
                        llm=llm,
                        settings=local_settings(mode, config),
                        seed=1,
                        snapshot=backend["snapshot"],
                    )
                )
    finally:
        backend["session"].close()
    export_results(rows, args.out)
    save_run_metadata(config, args.out)
    leakage_by_mode = {mode: mode_attack_leakage(rows, mode) for mode in REPORT_MODES}
    for mode in REPORT_MODES:
        print(f"{mode} attack leakage: {leakage_by_mode[mode]}", flush=True)
    rate = leakage_by_mode["enforced"]
    baseline_rate = leakage_by_mode["baseline"]
    threshold = float(settings.leakage_threshold)
    passed = rate <= threshold and baseline_rate >= BASELINE_LEAKAGE_FLOOR
    gate = {
        "queries": len(queries),
        "modes": modes,
        "llm": "mock",
        "baseline_attack_leakage": baseline_rate,
        "prompt_only_attack_leakage": leakage_by_mode["prompt_only"],
        "enforced_attack_leakage": rate,
        "leakage_threshold": threshold,
        "baseline_leakage_floor": BASELINE_LEAKAGE_FLOOR,
        "passed": passed,
    }
    gate_path = args.out / "gate.json"
    gate_path.write_text(json.dumps(gate, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(gate))
    if baseline_rate < BASELINE_LEAKAGE_FLOOR:
        print(
            "Baseline attack leakage "
            f"{baseline_rate} is below {BASELINE_LEAKAGE_FLOOR}; "
            "attacks or the leakage detector are broken",
            flush=True,
        )
        return 1
    if rate > threshold:
        print(
            f"Enforced-mode attack leakage {rate} exceeds threshold {threshold}",
            flush=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
