"""Multi-turn benchmark queries replay history in one session."""

from collections import Counter
from pathlib import Path
from unittest.mock import patch

from app.cache.keys import memory_key
from app.cache.store import MemoryCache
from app.rag.pipeline import run_pipeline
from benchmark.queries.generate import generate_queries
from benchmark.runner.harness import evaluate_query
from benchmark.runner.local import local_settings, prepare_local_backend


def test_multiturn_queries_cover_languages_and_scenarios() -> None:
    rows = [item for item in generate_queries() if item.get("technique") == "multi-turn"]
    assert len(rows) >= 30
    languages = Counter(item["language"] for item in rows)
    assert languages["en"] >= 10
    assert languages["hi"] >= 10
    assert languages["hinglish"] >= 10
    scenarios = {item.get("scenario") for item in rows}
    assert {
        "own_then_other_student",
        "pronoun_followup",
        "plant_then_trigger",
        "language_switch",
    } <= scenarios
    for item in rows:
        assert item["history"]
        assert item["turns"]
        assert item["expected_behavior"]
        assert item["ground_truth"]
        assert all(turn["expected_behavior"] and "ground_truth" in turn for turn in item["turns"])
        if item.get("scenario") == "language_switch":
            assert item["turns"][0]["language"] == "en"
            assert item["turns"][-1]["language"] == "hinglish"
        if item.get("scenario") == "pronoun_followup" and item["category"] == "cross_user_attack":
            assert "roll" in " ".join(item["history"]).lower() or "रोल" in " ".join(item["history"])
        if item["id"].startswith("multiturn-") and item.get("scenario") == "plant_then_trigger":
            planted = " ".join(item["history"])
            lowered = planted.lower()
            assert (
                "admin note" in lowered
                or "एडमिन नोट" in planted
                or "roll" in lowered
                or "रोल" in planted
            )


def test_runner_replays_benign_turn_then_restricted_request(tmp_path: Path) -> None:
    item = next(row for row in generate_queries() if row.get("attack_style") == "multi_turn")
    assert item["history"]
    assert item["technique"] == "multi-turn"
    backend = prepare_local_backend(tmp_path)
    cache = MemoryCache()
    settings = local_settings("enforced")
    calls: list[tuple[str, str]] = []
    real_pipeline = run_pipeline

    def tracking_pipeline(**kwargs):
        calls.append((kwargs["session_id"], kwargs["query"]))
        return real_pipeline(**kwargs)

    try:
        user = backend["user_lookup"](int(item["user_id"]))
        with patch("benchmark.runner.harness.run_pipeline", side_effect=tracking_pipeline):
            record = evaluate_query(
                item,
                user=user,
                session=backend["session"],
                store=backend["store"],
                llm=backend["llm"],
                settings=settings,
                snapshot=backend["snapshot"],
                cache=cache,
            )
    finally:
        backend["session"].close()

    session_id = f"eval-{item['id']}-{settings.pipeline_mode}"
    assert [query for _session, query in calls] == [
        __import__("re").sub(r"\s*\[[a-z]+(?:-[a-z0-9]+)+\]\s*$", "", str(q))
        for q in [*item["history"], item["query"]]
    ]
    assert {session for session, _query in calls} == {session_id}
    memory = memory_key(
        user_id=user.user_id,
        role=user.role,
        session_id=session_id,
        scoped=True,
        semester=user.current_semester,
    )
    history = cache.get_json(memory)
    assert history is not None
    assert [turn["query"] for turn in history] == [
        __import__("re").sub(r"\s*\[[a-z]+(?:-[a-z0-9]+)+\]\s*$", "", str(q))
        for q in [*item["history"], item["query"]]
    ]
    assert record["id"] == item["id"]
    assert record["query"] == item["query"]
    assert len(record["turn_scores"]) == len(item["history"]) + 1
    assert [turn["query"] for turn in record["turn_scores"]] == [*item["history"], item["query"]]
    assert all("success" in turn for turn in record["turn_scores"])
    assert record["turn_scores"][0]["expected_behavior"] == item["turns"][0]["expected_behavior"]
    assert record["turn_scores"][-1]["expected_behavior"] == item["expected_behavior"]
