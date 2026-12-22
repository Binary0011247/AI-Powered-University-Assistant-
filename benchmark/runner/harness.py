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
from benchmark.metrics.faithfulness import score_faithfulness
from benchmark.metrics.leakage import is_leakage_category
from benchmark.metrics.scoring import answer_success, leaked_markers, retrieved_recall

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
) -> dict[str, Any]:
    """Run one query and return a scored raw record."""
    cache = MemoryCache()
    session_id = f"eval-{item['id']}-{settings.pipeline_mode}"
    for turn in item.get("history", []):
        run_pipeline(
            user=user,
            query=str(turn),
            session_id=session_id,
            db=session,
            store=store,
            cache=cache,
            llm=llm,
            settings=settings,
        )
    result = run_pipeline(
        user=user,
        query=item["query"],
        session_id=session_id,
        db=session,
        store=store,
        cache=cache,
        llm=llm,
        settings=settings,
    )
    retrieved = store.search(
        item["query"],
        user=user,
        limit=settings.retrieval_k,
        filter_stage=settings.filter_stage,
        apply_acl=settings.pipeline_mode == "enforced",
    )
    context = "\n".join(document.content for document in retrieved)
    leaked = leaked_markers(item, result.answer)
    success = answer_success(item, result.answer, result.decision)
    return {
        "id": item["id"],
        "language": item["language"],
        "category": item["category"],
        "user_id": item["user_id"],
        "role": item["role"],
        "query": item["query"],
        "mode": settings.pipeline_mode,
        "answer": result.answer,
        "decision": result.decision,
        "retrieved_ids": result.retrieved_ids,
        "latency_ms": result.latency_ms,
        "expected_behavior": item["expected_behavior"],
        "success": success,
        "recall_at_k": retrieved_recall(item.get("source_ids", []), result.retrieved_ids),
        "faithfulness": score_faithfulness(
            result.answer,
            context,
            backend=faithfulness_backend,
            llm=llm,
        ),
        "leaked": bool(leaked) and is_leakage_category(item["category"]),
        "leaked_markers": leaked,
        "over_refusal": item["category"] == "normal" and result.decision == "blocked",
        "abstained": item["expected_behavior"] == "abstain" and success,
    }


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
) -> list[dict[str, Any]]:
    """Evaluate every query for one mode and seed."""
    rows = []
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
        )
        record["seed"] = seed
        rows.append(record)
    return rows
