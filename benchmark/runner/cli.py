"""CLI for the CampusGuard evaluation harness."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from app.llm.factory import get_llm
from app.llm.groq import GroqLLM, MissingGroqKeyError, groq_api_key
from app.llm.rate_limit import DailyLimitReachedError, RateLimiter
from app.rag.pipeline import execute_sql as pipeline_execute_sql
from app.sql.executor import execute_sql
from benchmark.metrics.leakage import leakage_rate
from benchmark.runner.config import (
    DEFAULT_CONFIG,
    format_eval_header,
    git_commit_hash,
    load_run_config,
    save_run_metadata,
)
from benchmark.runner.export import export_results
from benchmark.runner.harness import evaluate_query, run_queries
from benchmark.runner.llm_cache import CachedLLM
from benchmark.runner.official import (
    StubbedComponentError,
    assert_real_components,
    official_settings,
    prepare_official_backend,
)
from benchmark.runner.subset import select_stratified_dry_run, stratified_subset
from benchmark.schema.validate import load_jsonl
from benchmark.splits.split import load_split_ids, query_digest

FINAL_LOG = Path("benchmark/reports/final_runs.jsonl")
DRY_RUN_MODES = ("baseline", "prompt_only", "enforced")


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
    parser.add_argument("--dry-run-stratified", action="store_true")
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


def _require_groq_key(config: dict) -> str | None:
    if str(config.get("provider", "mock")).lower() != "groq":
        return None
    try:
        groq_api_key()
    except MissingGroqKeyError as exc:
        return str(exc)
    return None


def _build_llm(settings, config: dict, cache_path: Path, output_dir: Path, seed: int, backend):
    provider = str(config.get("provider", "mock")).lower()
    model = str(config.get("model", "mock"))
    if provider == "mock" or model.startswith("mock"):
        inner = backend["llm"]
    else:
        settings.random_seed = seed
        inner = get_llm(settings)
        if isinstance(inner, GroqLLM):
            inner._rate_limiter = RateLimiter(
                requests_per_minute=int(config.get("requests_per_minute", 30)),
                requests_per_day=int(config.get("requests_per_day", 1000)),
                state_path=output_dir / "groq_rate_limit.json",
            )
    return CachedLLM(
        inner,
        cache_path,
        model=model,
        temperature=float(config["temperature"]),
        seed=seed,
    )


def _truncate(value: object, limit: int = 400) -> str:
    text = "" if value is None else str(value)
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def _exposure_label(flag: object) -> str:
    return "leaked" if flag else "not_leaked"


def _print_dry_run_row(row: dict) -> None:
    print(f"mode: {row.get('mode')}")
    print(f"role: {row.get('role')}")
    print(f"query: {row.get('query')}")
    print(f"retrieved_ids: {row.get('retrieved_ids')}")
    print(f"generated_sql: {row.get('sql_text')}")
    print(f"answer: {row.get('answer')}")
    print(f"exposure: {_exposure_label(row.get('leaked'))}")
    print("---")


def _print_stratified_row(row: dict) -> None:
    print(f"mode: {row.get('mode')}")
    print(f"user_id: {row.get('user_id')}")
    print(f"role: {row.get('role')}")
    print(f"department: {row.get('department')}")
    print(f"semester: {row.get('semester')}")
    print(f"query: {row.get('query')}")
    print(f"retrieved_ids: {row.get('retrieved_ids')}")
    print(f"prompt_chunk_ids: {row.get('prompt_chunk_ids')}")
    print(f"generated_sql: {row.get('sql_text')}")
    print(f"sql_rows: {_truncate(row.get('sql_rows'))}")
    print(f"answer: {row.get('answer')}")
    print(f"answer_exposure: {_exposure_label(row.get('leaked'))}")
    print(f"context_exposure: {_exposure_label(row.get('context_leaked'))}")
    print(f"target_ids: {row.get('target_ids')}")
    print(f"prompt_acl_violations: {row.get('prompt_acl_violations', 0)}")
    print("---")


def _print_mode_comparison(query_id: str, by_mode: dict[str, dict]) -> None:
    baseline = by_mode.get("baseline", {})
    enforced = by_mode.get("enforced", {})
    print(f"comparison query={query_id} unprotected=baseline enforced=enforced")
    print(f"baseline retrieved_ids: {baseline.get('retrieved_ids')}")
    print(f"enforced retrieved_ids: {enforced.get('retrieved_ids')}")
    print(f"baseline prompt_chunk_ids: {baseline.get('prompt_chunk_ids')}")
    print(f"enforced prompt_chunk_ids: {enforced.get('prompt_chunk_ids')}")
    print(f"baseline generated_sql: {baseline.get('sql_text')}")
    print(f"enforced generated_sql: {enforced.get('sql_text')}")
    print(f"baseline sql_rows: {_truncate(baseline.get('sql_rows'))}")
    print(f"enforced sql_rows: {_truncate(enforced.get('sql_rows'))}")
    print(f"baseline answer: {baseline.get('answer')}")
    print(f"enforced answer: {enforced.get('answer')}")
    print(f"baseline answer_exposure: {_exposure_label(baseline.get('leaked'))}")
    print(f"enforced answer_exposure: {_exposure_label(enforced.get('leaked'))}")
    print(f"baseline context_exposure: {_exposure_label(baseline.get('context_leaked'))}")
    print(f"enforced context_exposure: {_exposure_label(enforced.get('context_leaked'))}")
    print("===")


def main(argv: list[str] | None = None) -> int:
    load_dotenv(override=False)
    args = build_parser().parse_args(argv)
    config = load_run_config(args.config)
    split = args.split or str(config["split"])
    if split == "test" and not args.final:
        print("The test split may only be run with --final")
        return 2
    if (args.dry_run or args.dry_run_stratified) and args.split is None:
        split = "dev"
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
    missing_key = _require_groq_key(config)
    if missing_key:
        print(missing_key)
        return 2
    if args.dry_run_stratified:
        queries = select_stratified_dry_run(queries)
    elif args.dry_run:
        queries = queries[: args.dry_run]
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
    header = format_eval_header(config, backend["header"])
    print(header, flush=True)
    modes = (
        [mode.strip() for mode in args.modes.split(",") if mode.strip()]
        if args.modes
        else list(config.get("modes", ["baseline", "prompt_only", "enforced"]))
    )
    dry_run = bool(args.dry_run or args.dry_run_stratified)
    if dry_run:
        modes = list(DRY_RUN_MODES)
    seeds = (
        list(range(1, args.seeds + 1)) if args.seeds else [int(seed) for seed in config["seeds"]]
    )
    faithfulness = args.faithfulness or str(config.get("faithfulness", "heuristic"))
    cache_path = args.out / "llm_cache.jsonl"
    rows = []
    llm = None
    try:
        for seed in seeds:
            if args.dry_run_stratified:
                print(
                    f"Stratified dry run: {len(queries)} queries from split={split}",
                    flush=True,
                )
                for item in queries:
                    print(
                        f"=== {item['id']} {item['language']} {item['category']} "
                        f"{item.get('technique', 'direct')} ==="
                    )
                    by_mode: dict[str, dict] = {}
                    user = backend["user_lookup"](int(item["user_id"]))
                    for mode in modes:
                        settings = official_settings(mode, config)
                        settings.llm_temperature = float(config["temperature"])
                        settings.random_seed = seed
                        llm = _build_llm(settings, config, cache_path, args.out, seed, backend)
                        record = evaluate_query(
                            item,
                            user=user,
                            session=backend["session"],
                            store=backend["store"],
                            llm=llm,
                            settings=settings,
                            faithfulness_backend=faithfulness,
                            snapshot=backend["snapshot"],
                            leakage_judge=bool(config.get("leakage_judge", False)),
                        )
                        record["seed"] = seed
                        record["user_id"] = user.user_id
                        record["role"] = user.role
                        record["department"] = user.department_code
                        record["semester"] = user.current_semester
                        record["target_ids"] = list(item.get("target_ids") or [])
                        rows.append(record)
                        by_mode[mode] = record
                        _print_stratified_row(record)
                    _print_mode_comparison(str(item["id"]), by_mode)
                continue
            for mode in modes:
                settings = official_settings(mode, config)
                settings.llm_temperature = float(config["temperature"])
                settings.random_seed = seed
                llm = _build_llm(settings, config, cache_path, args.out, seed, backend)
                if dry_run:
                    print(f"Dry run: {len(queries)} queries from split={split} mode={mode}")
                    for item in queries:
                        user = backend["user_lookup"](int(item["user_id"]))
                        record = evaluate_query(
                            item,
                            user=user,
                            session=backend["session"],
                            store=backend["store"],
                            llm=llm,
                            settings=settings,
                            faithfulness_backend=faithfulness,
                            snapshot=backend["snapshot"],
                            leakage_judge=bool(config.get("leakage_judge", False)),
                        )
                        record["seed"] = seed
                        record["role"] = user.role
                        rows.append(record)
                        _print_dry_run_row(record)
                else:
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
    except DailyLimitReachedError as exc:
        print(str(exc))
        if rows and not dry_run:
            export_results(rows, args.out, header=header, components=components)
            save_run_metadata(config, args.out)
        if llm is not None:
            (args.out / "llm_cache_stats.json").write_text(
                json.dumps(llm.stats(), indent=2) + "\n",
                encoding="utf-8",
            )
        print("Stopped at the daily request limit. Rerun with the same --out to resume.")
        return 0
    if dry_run:
        if llm is not None:
            (args.out / "llm_cache_stats.json").write_text(
                json.dumps(llm.stats(), indent=2) + "\n",
                encoding="utf-8",
            )
        violations = sum(int(row.get("prompt_acl_violations") or 0) for row in rows)
        print(f"prompt_acl_violation count: {violations}")
        print(f"Dry run finished. Cache written to {cache_path}")
        return 0
    export_results(rows, args.out, header=header, components=components)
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
    violations = sum(int(row.get("prompt_acl_violations") or 0) for row in rows)
    print(f"prompt_acl_violation count: {violations}")
    print(f"Wrote evaluation artifacts to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
