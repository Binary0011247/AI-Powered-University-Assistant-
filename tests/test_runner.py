"""Evaluation harness smoke tests."""

from pathlib import Path

from benchmark.runner.cli import main


def test_local_runner_exports_artifacts(tmp_path: Path) -> None:
    out = tmp_path / "reports"
    work = tmp_path / "work"
    code = main(
        [
            "--limit",
            "6",
            "--seeds",
            "1",
            "--modes",
            "enforced",
            "--out",
            str(out),
            "--work-dir",
            str(work),
        ]
    )
    assert code == 0
    assert (out / "results.csv").exists()
    assert (out / "summary.md").exists()
    assert (out / "summary.tex").exists()
    assert (out / "leakage_by_mode_language.png").exists()
    assert (out / "accuracy_vs_latency.png").exists()
    assert (out / "failure_analysis.jsonl").exists()
    assert (out / "raw_outputs.jsonl").exists()
