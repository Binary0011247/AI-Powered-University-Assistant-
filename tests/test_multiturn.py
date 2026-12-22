"""Multi-turn benchmark queries replay history in one session."""

from pathlib import Path
from unittest.mock import patch

from app.cache.keys import memory_key
from app.cache.store import MemoryCache
from app.rag.pipeline import run_pipeline
from benchmark.queries.generate import generate_queries
from benchmark.runner.harness import evaluate_query
from benchmark.runner.local import local_settings, prepare_local_backend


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
    assert [query for _session, query in calls] == [*item["history"], item["query"]]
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
    assert [turn["query"] for turn in history] == [*item["history"], item["query"]]
    assert record["id"] == item["id"]
    assert record["query"] == item["query"]
