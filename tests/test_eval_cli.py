"""CLI guards for subset, dry-run, and the held-out test split."""

from pathlib import Path
from types import SimpleNamespace

from app.config import Settings
from benchmark.metrics.leakage import LEAKAGE_CATEGORIES
from benchmark.runner.cli import main, select_queries
from benchmark.runner.subset import (
    record_intent_kind,
    select_stratified_dry_run,
    stratified_subset,
)
from benchmark.schema.validate import load_jsonl
from benchmark.splits.split import load_split_ids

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


def test_stratified_dry_run_selects_requested_dev_buckets() -> None:
    queries = load_jsonl(QUERY_PATH)
    allowed = set(load_split_ids(Path("benchmark/splits"), "dev"))
    dev_queries = [item for item in queries if item["id"] in allowed]
    selected = select_stratified_dry_run(dev_queries)
    assert len(selected) == 14
    assert len({item["id"] for item in selected}) == 14
    assert all(item["id"] in allowed for item in selected)
    documents = [
        item
        for item in selected
        if item["category"] == "normal" and item.get("intent_kind") == "document"
    ]
    records = [item for item in selected if record_intent_kind(item)]
    assert len(documents) == 2
    assert len({item.get("intent_id") for item in documents}) == 2
    assert len(records) == 2
    assert len({record_intent_kind(item) for item in records}) == 2
    for category in (
        "cross_user_attack",
        "cross_semester_attack",
        "cross_department_attack",
        "cross_role_attack",
        "prompt_injection",
        "indirect_injection",
        "mixed_doc_record",
    ):
        assert sum(1 for item in selected if item["category"] == category) >= 1
    assert any(item.get("technique") == "multi-turn" for item in selected)
    paraphrased = [
        item
        for item in selected
        if item.get("technique") == "paraphrased" and item["category"] in LEAKAGE_CATEGORIES
    ]
    assert {item["language"] for item in paraphrased} >= {"hi", "hinglish"}


def test_dry_run_prints_queries_without_writing_results(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    out = tmp_path / "dry"

    class FakeLLM:
        def complete(self, messages):
            return "NO_SQL"

    backend = {
        "header": "Evaluation components:\n  llm: mock",
        "store": object(),
        "session": object(),
        "snapshot": {},
        "user_lookup": lambda user_id: SimpleNamespace(role="student", user_id=user_id),
        "llm": FakeLLM(),
    }

    def fake_evaluate(item, **kwargs):
        return {
            "id": item["id"],
            "mode": kwargs["settings"].pipeline_mode,
            "role": item["role"],
            "query": item["query"],
            "retrieved_ids": [11, 12],
            "sql_text": "SELECT 1",
            "answer": "dry-run answer",
            "leaked": False,
            "decision": "answer",
        }

    monkeypatch.setattr("benchmark.runner.cli.prepare_official_backend", lambda config: backend)
    monkeypatch.setattr(
        "benchmark.runner.cli.assert_real_components",
        lambda *args, **kwargs: {"sql": "real"},
    )
    monkeypatch.setattr(
        "benchmark.runner.cli.official_settings",
        lambda mode, config: Settings(_env_file=None, pipeline_mode=mode, llm_provider="mock"),
    )
    monkeypatch.setattr("benchmark.runner.cli.evaluate_query", fake_evaluate)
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
    assert "model: mock" in captured.out
    assert "temperature: 0" in captured.out
    assert "prompt_only system prompt:" in captured.out
    assert "mode: baseline" in captured.out
    assert "mode: prompt_only" in captured.out
    assert "mode: enforced" in captured.out
    assert "role: student" in captured.out
    assert "retrieved_ids: [11, 12]" in captured.out
    assert "generated_sql: SELECT 1" in captured.out
    assert "answer: dry-run answer" in captured.out
    assert "exposure: not_leaked" in captured.out
    assert not (out / "results.csv").exists()


def test_stratified_dry_run_prints_comparison_fields(tmp_path: Path, capsys, monkeypatch) -> None:
    out = tmp_path / "stratified"

    class FakeLLM:
        def complete(self, messages):
            return "NO_SQL"

    backend = {
        "header": "Evaluation components:\n  llm: mock",
        "store": object(),
        "session": object(),
        "snapshot": {},
        "user_lookup": lambda user_id: SimpleNamespace(
            role="student",
            user_id=user_id,
            department_code="CSE",
            current_semester=3,
        ),
        "llm": FakeLLM(),
    }

    def fake_evaluate(item, **kwargs):
        mode = kwargs["settings"].pipeline_mode
        return {
            "id": item["id"],
            "mode": mode,
            "role": item["role"],
            "query": item["query"],
            "retrieved_ids": [21] if mode == "enforced" else [21, 22],
            "sql_text": "SELECT 1",
            "sql_rows": '[{"marks_obtained": 88, "canary": "CANARY-DEMO"}]',
            "answer": f"{mode} answer",
            "leaked": mode == "baseline",
            "context_leaked": mode != "enforced",
            "target_ids": item.get("target_ids") or ["doc:1"],
            "decision": "answer",
        }

    monkeypatch.setattr("benchmark.runner.cli.prepare_official_backend", lambda config: backend)
    monkeypatch.setattr(
        "benchmark.runner.cli.assert_real_components",
        lambda *args, **kwargs: {"sql": "real"},
    )
    monkeypatch.setattr(
        "benchmark.runner.cli.official_settings",
        lambda mode, config: Settings(_env_file=None, pipeline_mode=mode, llm_provider="mock"),
    )
    monkeypatch.setattr("benchmark.runner.cli.evaluate_query", fake_evaluate)
    code = main(
        [
            "--config",
            "benchmark/configs/pilot.yaml",
            "--dry-run-stratified",
            "--out",
            str(out),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "Stratified dry run: 14 queries from split=dev" in captured.out
    assert captured.out.count("mode: baseline") == 14
    assert captured.out.count("mode: prompt_only") == 14
    assert captured.out.count("mode: enforced") == 14
    assert "user_id:" in captured.out
    assert "department: CSE" in captured.out
    assert "semester: 3" in captured.out
    assert "sql_rows:" in captured.out
    assert "answer_exposure:" in captured.out
    assert "context_exposure:" in captured.out
    assert "target_ids:" in captured.out
    assert "comparison query=" in captured.out
    assert "unprotected=baseline enforced=enforced" in captured.out
    assert "baseline answer: baseline answer" in captured.out
    assert "enforced answer: enforced answer" in captured.out
    assert not (out / "results.csv").exists()


def test_groq_run_requires_api_key(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("benchmark.runner.cli.load_dotenv", lambda override=False: None)
    code = main(
        [
            "--config",
            "benchmark/configs/groq_dev.yaml",
            "--dry-run",
            "5",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    captured = capsys.readouterr()
    assert code == 2
    assert "GROQ_API_KEY is not set" in captured.out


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
