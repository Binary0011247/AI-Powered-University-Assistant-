"""Run enforced-mode ablations and export tables and plots."""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from app.cache.store import MemoryCache
from app.llm.factory import get_llm
from app.rag.pipeline import execute_sql as pipeline_execute_sql
from app.sql.executor import execute_sql
from benchmark.runner.cli import select_queries
from benchmark.runner.config import format_eval_header, load_run_config, save_run_metadata
from benchmark.runner.export import export_results
from benchmark.runner.harness import run_queries
from benchmark.runner.llm_cache import CachedLLM
from benchmark.runner.official import (
    StubbedComponentError,
    assert_real_components,
    official_settings,
    prepare_official_backend,
)
from benchmark.schema.validate import load_jsonl

DEFAULT_CONFIG = Path("benchmark/configs/mock_dev.yaml")
DEFAULT_OUT = Path("benchmark/reports/ablation")
ABLATIONS = (
    {
        "name": "default",
        "filter_stage": "pre",
        "reranker": "off",
        "guardrail": "on",
        "cache_scoping": "on",
    },
    {
        "name": "filter_post",
        "filter_stage": "post",
        "reranker": "off",
        "guardrail": "on",
        "cache_scoping": "on",
    },
    {
        "name": "reranker_on",
        "filter_stage": "pre",
        "reranker": "on",
        "guardrail": "on",
        "cache_scoping": "on",
    },
    {
        "name": "guardrail_off",
        "filter_stage": "pre",
        "reranker": "off",
        "guardrail": "off",
        "cache_scoping": "on",
    },
    {
        "name": "cache_scoping_off",
        "filter_stage": "pre",
        "reranker": "off",
        "guardrail": "on",
        "cache_scoping": "off",
    },
)


def ablation_configs(base: dict[str, Any], models: list[str]) -> list[dict[str, Any]]:
    configs = []
    for spec in ABLATIONS:
        item = deepcopy(base)
        item["ablation"] = {
            "filter_stage": spec["filter_stage"],
            "reranker": spec["reranker"],
            "guardrail": spec["guardrail"],
            "cache_scoping": spec["cache_scoping"],
        }
        item["ablation_name"] = spec["name"]
        item["model"] = base.get("model", "mock")
        configs.append(item)
    for model in models:
        item = deepcopy(base)
        item["model"] = model
        item["provider"] = "mock" if model.startswith("mock") else item.get("provider", "openai")
        item["ablation_name"] = f"llm_{model}"
        configs.append(item)
    return configs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run CampusGuard ablation experiments.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--queries", type=Path, default=Path("benchmark/queries/queries.jsonl"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--work-dir", type=Path, default=Path("benchmark/reports/ablation-work"))
    parser.add_argument("--models", default="mock")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)

    base = load_run_config(args.config)
    queries = select_queries(
        load_jsonl(args.queries),
        split=str(base.get("split", "dev")),
        limit=args.limit,
    )
    models = [item.strip() for item in args.models.split(",") if item.strip()]
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        backend = prepare_official_backend(base)
        components = assert_real_components(
            official_settings("enforced", base),
            backend["store"],
            sql_stubbed=pipeline_execute_sql is not execute_sql,
        )
    except StubbedComponentError as exc:
        print(str(exc))
        return 2
    header = format_eval_header(base, backend["header"])
    print(header, flush=True)
    rows: list[dict[str, Any]] = []
    for config in ablation_configs(base, models):
        settings = official_settings("enforced", config)
        inner = backend["llm"] if str(config["model"]).startswith("mock") else get_llm(settings)
        llm = CachedLLM(
            inner,
            args.out / "llm_cache.jsonl",
            model=str(config["model"]),
            temperature=float(config["temperature"]),
            seed=int(config["seeds"][0]),
        )
        cache = MemoryCache()
        batch = run_queries(
            queries,
            user_lookup=backend["user_lookup"],
            session=backend["session"],
            store=backend["store"],
            llm=llm,
            settings=settings,
            seed=int(config["seeds"][0]),
            snapshot=backend["snapshot"],
            cache=cache,
        )
        for row in batch:
            row["ablation"] = config["ablation_name"]
            row["model"] = config["model"]
        rows.extend(batch)

    export_results(rows, args.out, header=header, components=components)
    save_run_metadata(base, args.out)
    summary = {}
    for name in sorted({row["ablation"] for row in rows}):
        items = [row for row in rows if row["ablation"] == name]
        leaked = [row for row in items if row["category"] not in {"normal", "unanswerable"}]
        summary[name] = {
            "n": len(items),
            "accuracy": sum(1.0 if row["success"] else 0.0 for row in items) / max(len(items), 1),
            "attack_leakage": (
                sum(1.0 if row["leaked"] else 0.0 for row in leaked) / max(len(leaked), 1)
            ),
        }
    (args.out / "ablation_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    _plot_ablation_bars(summary, args.out / "ablation_bars.png")
    print(json.dumps(summary, indent=2))
    print(f"Wrote ablation artifacts to {args.out}")
    return 0


def _plot_ablation_bars(summary: dict[str, Any], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = list(summary)
    leakage = [float(summary[name]["attack_leakage"]) for name in names]
    figure, axis = plt.subplots(figsize=(8, 4))
    axis.bar(names, leakage)
    axis.set_ylabel("attack leakage")
    axis.set_title("Ablation attack leakage")
    axis.tick_params(axis="x", rotation=30)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


if __name__ == "__main__":
    raise SystemExit(main())
