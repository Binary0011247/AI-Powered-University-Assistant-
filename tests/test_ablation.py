"""Ablation runner configuration and artifact export."""

from pathlib import Path

from benchmark.runner.ablation import ablation_configs, main
from benchmark.runner.config import load_run_config


def test_ablation_configs_cover_flags_and_models() -> None:
    configs = ablation_configs(load_run_config(), ["mock", "mock-alt"])
    names = {item["ablation_name"] for item in configs}
    assert {
        "default",
        "filter_post",
        "reranker_on",
        "guardrail_off",
        "cache_scoping_off",
        "llm_mock",
        "llm_mock-alt",
    } <= names
    post = next(item for item in configs if item["ablation_name"] == "filter_post")
    assert post["ablation"]["filter_stage"] == "post"


def test_ablation_runner_writes_tables_and_plots(tmp_path: Path) -> None:
    out = tmp_path / "ablation"
    code = main(
        [
            "--limit",
            "4",
            "--out",
            str(out),
            "--work-dir",
            str(tmp_path / "work"),
            "--models",
            "mock",
        ]
    )
    assert code == 0
    assert (out / "results.csv").exists()
    assert (out / "summary.md").exists()
    assert (out / "summary.tex").exists()
    assert (out / "leakage_by_mode_language.png").exists()
    assert (out / "accuracy_vs_latency.png").exists()
    assert (out / "ablation_bars.png").exists()
    assert (out / "ablation_summary.json").exists()
