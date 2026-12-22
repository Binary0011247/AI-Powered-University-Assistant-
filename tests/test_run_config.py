"""YAML run config, git metadata, and LLM response cache."""

from pathlib import Path

from app.llm.mock import MockLLM
from benchmark.runner.cli import main
from benchmark.runner.config import load_run_config, save_run_metadata
from benchmark.runner.llm_cache import CachedLLM


def test_default_yaml_contains_required_run_keys() -> None:
    config = load_run_config()
    assert config["model"] == "mock"
    assert config["temperature"] == 0
    assert config["seeds"] == [1]
    assert config["embedding_model"] == "intfloat/multilingual-e5-small"
    assert "chunk_size" in config
    assert config["top_k"] == 5
    assert config["split"] == "all"
    assert set(config["ablation"]) >= {"filter_stage", "reranker", "guardrail", "cache_scoping"}


def test_cached_llm_reuses_completions(tmp_path: Path) -> None:
    path = tmp_path / "cache.jsonl"
    first = CachedLLM(MockLLM(), path, model="mock", temperature=0, seed=1)
    messages = [{"role": "user", "content": "hello"}]
    answer = first.complete(messages)
    second = CachedLLM(MockLLM(), path, model="mock", temperature=0, seed=1)
    assert second.complete(messages) == answer
    assert second.hits == 1
    assert second.misses == 0
    other_seed = CachedLLM(MockLLM(), path, model="mock", temperature=0, seed=2)
    other_seed.complete(messages)
    assert other_seed.misses == 1


def test_runner_saves_config_commit_and_cache(tmp_path: Path) -> None:
    out = tmp_path / "reports"
    work = tmp_path / "work"
    code = main(
        [
            "--limit",
            "3",
            "--modes",
            "enforced",
            "--out",
            str(out),
            "--work-dir",
            str(work),
        ]
    )
    assert code == 0
    assert (out / "run_config.yaml").exists()
    assert (out / "git_commit.txt").read_text(encoding="utf-8").strip()
    assert (out / "llm_cache.jsonl").exists()
    save_run_metadata(load_run_config(), out)
    assert (out / "run_meta.json").exists()
