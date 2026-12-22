"""CLI guards for subset, dry-run, and the held-out test split."""

from pathlib import Path

from benchmark.runner.cli import main, select_queries
from benchmark.runner.subset import stratified_subset
from benchmark.schema.validate import load_jsonl

QUERY_PATH = Path("benchmark/queries/queries.jsonl")


def test_stratified_subset_keeps_languages_and_categories() -> None:
    queries = load_jsonl(QUERY_PATH)
    subset = stratified_subset(queries, 21, seed=42)
    assert len(subset) == 21
    assert {item["language"] for item in subset} == {"en", "hi", "hinglish"}
    assert len({item["category"] for item in subset}) >= 5


def test_test_split_requires_final_flag(tmp_path: Path) -> None:
    code = main(
        [
            "--config",
            "benchmark/configs/final.yaml",
            "--dry-run",
            "5",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2


def test_dry_run_prints_queries_without_writing_results(tmp_path: Path, capsys) -> None:
    out = tmp_path / "dry"
    code = main(
        [
            "--config",
            "benchmark/configs/pilot.yaml",
            "--dry-run",
            "5",
            "--subset",
            "9",
            "--out",
            str(out),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "Dry run: 5 queries" in captured.out
    assert not (out / "results.csv").exists()


def test_final_run_refuses_changed_digest(tmp_path: Path) -> None:
    config_path = tmp_path / "final.yaml"
    original = Path("benchmark/configs/final.yaml").read_text(encoding="utf-8")
    rewritten = []
    for line in original.splitlines():
        if line.startswith("split_digest:"):
            rewritten.append("split_digest: deadbeef")
        else:
            rewritten.append(line)
    if not any(line.startswith("split_digest:") for line in rewritten):
        rewritten.append("split_digest: deadbeef")
    config_path.write_text("\n".join(rewritten) + "\n", encoding="utf-8")
    code = main(
        [
            "--config",
            str(config_path),
            "--final",
            "--dry-run",
            "1",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2


def test_final_test_run_is_logged(tmp_path: Path, monkeypatch) -> None:
    log_path = tmp_path / "final_runs.jsonl"
    monkeypatch.setattr("benchmark.runner.cli.FINAL_LOG", log_path)
    queries = select_queries(load_jsonl(QUERY_PATH), split="test", subset=3)
    assert queries
    code = main(
        [
            "--config",
            "benchmark/configs/final.yaml",
            "--final",
            "--subset",
            "3",
            "--modes",
            "enforced",
            "--out",
            str(tmp_path / "final"),
            "--work-dir",
            str(tmp_path / "work"),
        ]
    )
    assert code == 0
    assert log_path.exists()
    assert "test" in log_path.read_text(encoding="utf-8")
