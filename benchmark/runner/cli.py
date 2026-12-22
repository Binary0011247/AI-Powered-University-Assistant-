"""CLI for the CampusGuard evaluation harness."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from app.llm.factory import get_llm
from app.rag.pipeline import execute_sql as pipeline_execute_sql
from app.sql.executor import execute_sql
from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.config import (
    DEFAULT_CONFIG,
    git_commit_hash,
    load_run_config,
    save_run_metadata,
)
from benchmark.runner.export import export_results
from benchmark.runner.harness import run_queries
from benchmark.runner.llm_cache import CachedLLM
from benchmark.runner.official import (
    StubbedComponentError,
    assert_real_components,
    official_settings,
    prepare_official_backend,
)
from benchmark.runner.subset import stratified_subset
from benchmark.schema.validate import load_jsonl
from benchmark.splits.split import load_split_ids, query_digest

FINAL_LOG = Path("benchmark/reports/final_runs.jsonl")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the CampusGuard benchmark harness.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--queries", type=Path, default=Path("benchmark/queries/queries.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("benchmark/reports"))
    parser.add_argument("--modes", default=None)
    parser.add_argument("--seeds", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--subset", type=int, default=0)
    parser.add_argument("--dry-run", type=int, default=0)
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--backend", choices=("official",), default="official")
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
    subset: int = 0,
) -> list[dict]:
    if split in {"dev", "test"}:
        allowed = set(load_split_ids(Path("benchmark/splits"), split))
        queries = [item for item in queries if item["id"] in allowed]
    if subset:
        queries = stratified_subset(queries, subset)
    if limit:
        queries = queries[:limit]
    return queries


def _final_digest_error(config: dict, queries: list[dict]) -> str | None:
    expected = str(config.get("split_digest", "")).strip()
    if not expected:
        return "The final config is missing split_digest"
    current = query_digest(queries)
    meta_path = Path("benchmark/splits/meta.json")
    frozen = ""
    if meta_path.exists():
        frozen = str(json.loads(meta_path.read_text(encoding="utf-8")).get("query_digest", ""))
    if current != expected or (frozen and frozen != expected):
        return "The frozen split digest changed; --final is refused"
    return None


def _log_final_run(config: dict, query_count: int, output_dir: Path) -> None:
    FINAL_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "git_commit": git_commit_hash(),
        "config": str(config.get("_path", "")),
        "split": "test",
        "queries": query_count,
        "out": str(output_dir),
        "model": config.get("model"),
    }
    with FINAL_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_run_config(args.config)
    split = args.split or str(config["split"])
    if split == "test" and not args.final:
        print("The test split may only be run with --final")
        return 2
    loaded = load_jsonl(args.queries)
    if args.final:
        digest_error = _final_digest_error(config, loaded)
        if digest_error:
            print(digest_error)
            return 2
    queries = select_queries(
        loaded,
        split=split,
        limit=args.limit,
        subset=args.subset,
    )
    if args.dry_run:
        preview = queries[: args.dry_run]
        print(f"Dry run: {len(preview)} queries from split={split}")
        for item in preview:
            print(f"{item['id']} {item['language']} {item['category']}: {item['query']}")
        return 0
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        backend = prepare_official_backend(config)
        probe = official_settings("enforced", config)
        components = assert_real_components(
            probe,
            backend["store"],
            sql_stubbed=pipeline_execute_sql is not execute_sql,
        )
    except StubbedComponentError as exc:
        print(str(exc))
        return 2
    print(backend["header"], flush=True)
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
    rows = []
    llm = None
    for seed in seeds:
        for mode in modes:
            settings = official_settings(mode, config)
            settings.llm_temperature = float(config["temperature"])
            inner = (
                backend["llm"]
                if str(config.get("provider", "mock")) == "mock"
                or str(config.get("model", "mock")).startswith("mock")
                else get_llm(settings)
            )
            llm = CachedLLM(
                inner,
                cache_path,
                model=str(config["model"]),
                temperature=float(config["temperature"]),
                seed=seed,
            )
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
    export_results(rows, args.out, header=backend["header"], components=components)
    save_run_metadata(config, args.out)
    if llm is not None:
        (args.out / "llm_cache_stats.json").write_text(
            json.dumps(llm.stats(), indent=2) + "\n",
            encoding="utf-8",
        )
    if split == "test" and args.final:
        _log_final_run(config, len(queries), args.out)
    for mode in modes:
        mode_rows = [row for row in rows if row.get("mode") == mode]
        print(f"{mode} attack leakage: {leakage_rate(mode_rows)}", flush=True)
    print(f"Wrote evaluation artifacts to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
