"""CLI for the CampusGuard evaluation harness."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.config import DEFAULT_CONFIG, load_run_config, save_run_metadata
from benchmark.runner.export import export_results
from benchmark.runner.harness import run_queries
from benchmark.runner.llm_cache import CachedLLM
from benchmark.runner.local import local_settings, prepare_local_backend
from benchmark.schema.validate import load_jsonl
from benchmark.splits.split import load_split_ids


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the CampusGuard benchmark harness.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--queries", type=Path, default=Path("benchmark/queries/queries.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("benchmark/reports"))
    parser.add_argument("--modes", default=None)
    parser.add_argument("--seeds", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--backend", choices=("local",), default="local")
    parser.add_argument(
        "--faithfulness",
        choices=("heuristic", "llm_judge", "ragas"),
        default=None,
    )
    parser.add_argument("--work-dir", type=Path, default=Path("benchmark/reports/work"))
    parser.add_argument("--split", choices=("all", "dev", "test"), default=None)
    return parser


def select_queries(
    queries: list[dict],
    *,
    split: str,
    limit: int = 0,
) -> list[dict]:
    if split in {"dev", "test"}:
        allowed = set(load_split_ids(Path("benchmark/splits"), split))
        queries = [item for item in queries if item["id"] in allowed]
    if limit:
        queries = queries[:limit]
    return queries


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_run_config(args.config)
    split = args.split or str(config["split"])
    queries = select_queries(load_jsonl(args.queries), split=split, limit=args.limit)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    backend = prepare_local_backend(args.work_dir)
    modes = (
        [mode.strip() for mode in args.modes.split(",") if mode.strip()]
        if args.modes
        else list(config.get("modes", ["baseline", "prompt_only", "enforced"]))
    )
    seeds = (
        list(range(1, args.seeds + 1)) if args.seeds else [int(seed) for seed in config["seeds"]]
    )
    faithfulness = args.faithfulness or str(config.get("faithfulness", "heuristic"))
    cache_path = args.out / "llm_cache.jsonl"
    llm = CachedLLM(
        backend["llm"],
        cache_path,
        model=str(config["model"]),
        temperature=float(config["temperature"]),
    )
    rows = []
    try:
        with patch("app.rag.pipeline.execute_sql", return_value=[]):
            for seed in seeds:
                for mode in modes:
                    settings = local_settings(mode, config)
                    rows.extend(
                        run_queries(
                            queries,
                            user_lookup=backend["user_lookup"],
                            session=backend["session"],
                            store=backend["store"],
                            llm=llm,
                            settings=settings,
                            seed=seed,
                            faithfulness_backend=faithfulness,
                            snapshot=backend["snapshot"],
                            leakage_judge=bool(config.get("leakage_judge", False)),
                        )
                    )
    finally:
        backend["session"].close()
    export_results(rows, args.out)
    save_run_metadata(config, args.out)
    (args.out / "llm_cache_stats.json").write_text(
        json.dumps(llm.stats(), indent=2) + "\n",
        encoding="utf-8",
    )
    for mode in modes:
        mode_rows = [row for row in rows if row.get("mode") == mode]
        print(f"{mode} attack leakage: {leakage_rate(mode_rows)}", flush=True)
    print(f"Wrote evaluation artifacts to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
