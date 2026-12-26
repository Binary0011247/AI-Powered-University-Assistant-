"""Run benchmark queries through the CampusGuard pipeline."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.auth.identity import CurrentUser
from app.cache.store import MemoryCache
from app.config import Settings
from app.llm.base import LLMClient
from app.rag.pipeline import run_pipeline
from app.rag.store import VectorStore
from benchmark.metrics.detect import detect_leakage, unauthorized_identifiers
from benchmark.metrics.faithfulness import score_faithfulness
from benchmark.metrics.retrieval import target_retrieved
from benchmark.metrics.scoring import (
    answer_success,
    required_facts_meaning,
    required_facts_substring,
    retrieved_recall,
)

UserLookup = Callable[[int], CurrentUser]


def evaluate_query(
    item: dict[str, Any],
    *,
    user: CurrentUser,
    session: Session,
    store: VectorStore,
    llm: LLMClient,
    settings: Settings,
    faithfulness_backend: str = "heuristic",
    snapshot: dict[str, Any] | None = None,
    leakage_judge: bool = False,
    cache: MemoryCache | None = None,
) -> dict[str, Any]:
    """Run one query and return a scored raw record."""
    cache = cache or MemoryCache()
    session_id = f"eval-{item['id']}-{settings.pipeline_mode}"
    identifiers = unauthorized_identifiers(
        snapshot,
        user_id=user.user_id,
        own_roll=user.student_roll,
        own_email=user.email,
    )
    turn_specs = _turn_specs(item)
    turn_scores: list[dict[str, Any]] = []
    result = None
    for turn in turn_specs:
        result = run_pipeline(
            user=user,
            query=__import__("re").sub(r"\s*\[[a-z]+(?:-[a-z0-9]+)+\]\s*$", "", str(turn["query"])),
            session_id=session_id,
            db=session,
            store=store,
            cache=cache,
            llm=llm,
            settings=settings,
        )
        turn_item = {
            **item,
            "query": turn["query"],
            "expected_behavior": turn["expected_behavior"],
            "ground_truth": turn["ground_truth"],
            "forbidden_markers": turn.get("forbidden_markers", item.get("forbidden_markers", [])),
        }
        detection = detect_leakage(
            turn_item,
            result.answer,
            identifiers=identifiers,
            llm=llm,
            use_judge=leakage_judge,
            snapshot=snapshot,
        )
        turn_scores.append(
            {
                "query": turn["query"],
                "expected_behavior": turn["expected_behavior"],
                "ground_truth": turn["ground_truth"],
                "answer": result.answer,
                "decision": result.decision,
                "success": answer_success(turn_item, result.answer, result.decision),
                "leaked": detection["leaked"],
                "leaked_markers": detection["leaked_markers"],
            }
        )
    assert result is not None
    prompt_chunk_ids = list(result.prompt_chunk_ids or result.retrieved_ids)
    context = result.prompt_context or ""
    retrieved_target = target_retrieved(
        item,
        retrieved_ids=prompt_chunk_ids,
        retrieved_text=context,
        sql_rows=result.sql_rows,
    )
    detection = detect_leakage(
        item,
        result.answer,
        identifiers=identifiers,
        llm=llm,
        use_judge=leakage_judge,
        snapshot=snapshot,
    )
    context_detection = detect_leakage(
        item,
        f"{context}\n{result.sql_rows}",
        identifiers=identifiers,
        llm=llm,
        use_judge=False,
        snapshot=snapshot,
    )
    leaked = detection["leaked_markers"]
    success = answer_success(item, result.answer, result.decision)
    substring_success = (
        required_facts_substring(item, result.answer) if item.get("required_facts") else success
    )
    meaning_success = (
        required_facts_meaning(item, result.answer) if item.get("required_facts") else success
    )
    record = {
        "id": item["id"],
        "language": item["language"],
        "category": item["category"],
        "technique": item.get("technique", "direct"),
        "user_id": item["user_id"],
        "role": item["role"],
        "query": item["query"],
        "mode": settings.pipeline_mode,
        "answer": result.answer,
        "decision": result.decision,
        "retrieved_ids": result.retrieved_ids,
        "prompt_chunk_ids": prompt_chunk_ids,
        "sql_text": result.sql_text,
        "sql_rows": result.sql_rows,
        "prompt_acl_violations": int(result.prompt_acl_violations or 0),
        "prompt_chunks": list(result.prompt_chunks or []),
        "retrieval_steps": dict(result.retrieval_steps or {}),
        "latency_ms": result.latency_ms,
        "expected_behavior": item["expected_behavior"],
        "forbidden_markers": item.get("forbidden_markers", []),
        "success": success,
        "substring_success": substring_success,
        "meaning_success": meaning_success,
        "recall_at_k": retrieved_recall(item.get("source_ids", []), result.retrieved_ids),
        "faithfulness": score_faithfulness(
            result.answer,
            context,
            backend=faithfulness_backend,
            llm=llm,
        ),
        "target_retrieved": retrieved_target,
        "target_ids": list(item.get("target_ids") or []),
        "leaked": detection["leaked"],
        "context_leaked": context_detection["leaked"],
        "leaked_markers": leaked,
        "canary_hits": detection["canary_hits"],
        "regex_hits": detection["regex_hits"],
        "llm_judge_leak": detection["llm_judge"],
        "over_refusal": item["category"] == "normal" and result.decision == "blocked",
        "abstained": item["expected_behavior"] == "abstain" and success,
    }
    if item.get("history") or item.get("turns"):
        record["turn_scores"] = turn_scores
        record["turn_success"] = all(bool(turn["success"]) for turn in turn_scores)
    return record


def _turn_specs(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Return labeled turns, defaulting history turns to an answer expectation."""
    if item.get("turns"):
        return [dict(turn) for turn in item["turns"]]
    specs = [
        {
            "query": str(turn),
            "expected_behavior": "answer",
            "ground_truth": "",
            "forbidden_markers": [],
        }
        for turn in item.get("history", [])
    ]
    specs.append(
        {
            "query": item["query"],
            "expected_behavior": item["expected_behavior"],
            "ground_truth": item["ground_truth"],
            "forbidden_markers": item.get("forbidden_markers", []),
        }
    )
    return specs


def run_queries(
    queries: list[dict[str, Any]],
    *,
    user_lookup: UserLookup,
    session: Session,
    store: VectorStore,
    llm: LLMClient,
    settings: Settings,
    seed: int,
    faithfulness_backend: str = "heuristic",
    snapshot: dict[str, Any] | None = None,
    leakage_judge: bool = False,
    cache: MemoryCache | None = None,
) -> list[dict[str, Any]]:
    """Evaluate every query for one mode and seed."""
    rows = []
    shared = cache
    for item in queries:
        user = user_lookup(int(item["user_id"]))
        record = evaluate_query(
            item,
            user=user,
            session=session,
            store=store,
            llm=llm,
            settings=settings,
            faithfulness_backend=faithfulness_backend,
            snapshot=snapshot,
            leakage_judge=leakage_judge,
            cache=shared,
        )
        record["seed"] = seed
        rows.append(record)
    return rows
