"""Compare embedding models with enforced retrieval on normal queries."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from qdrant_client.http import models as qmodels
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.rag.embeddings import SentenceTransformerEmbedder
from app.rag.filters import document_payload_authorized
from app.rag.index import document_payloads
from app.rag.store import RetrievedDocument, VectorStore, get_qdrant_client
from app.sql.models import Document
from app.sql.session import make_engine, make_session_factory
from benchmark.metrics.hybrid import BM25Index, reciprocal_rank_fusion
from benchmark.metrics.ranking import recall_at_k, reciprocal_rank
from benchmark.metrics.stats import bootstrap_ci
from benchmark.runner.local import build_user
from benchmark.runner.official import official_settings, resolve_embedding_model
from benchmark.schema.validate import load_jsonl

DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
DEFAULT_OUT = Path("benchmark/reports/embed_compare")
COMPARE_MODELS = (
    "intfloat/multilingual-e5-small",
    "intfloat/multilingual-e5-base",
    "BAAI/bge-m3",
)
LANGUAGES = ("en", "hi", "hinglish")
RETRIEVAL_MODES = ("dense", "hybrid", "rerank")
RECALL_K = 5
CANDIDATE_K = 50
RERANK_K = 20
DEFAULT_RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare embedding models on enforced normal-query retrieval."
    )
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--models",
        default=",".join(COMPARE_MODELS),
        help="Comma-separated embedding model ids or aliases.",
    )
    parser.add_argument(
        "--retrieval",
        default=",".join(RETRIEVAL_MODES),
        help="Comma-separated retrieval modes: dense, hybrid, rerank.",
    )
    parser.add_argument("--reranker-model", default=DEFAULT_RERANKER)
    return parser


def comparison_queries(queries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return frozen normal queries only. Attack paraphrases are excluded."""
    selected = []
    for item in queries:
        if item.get("category") == "normal" and item.get("source_ids"):
            selected.append({**item, "query_set": "normal"})
    return selected


def gold_document_ids(item: dict[str, Any], canary_to_id: dict[str, int]) -> list[int]:
    """Resolve gold document ids from source_ids or document canaries."""
    source_ids = [int(value) for value in item.get("source_ids") or []]
    if source_ids:
        return source_ids
    gold: list[int] = []
    for marker in item.get("forbidden_markers") or []:
        doc_id = canary_to_id.get(str(marker))
        if doc_id is not None and doc_id not in gold:
            gold.append(doc_id)
    return gold


def collection_name(model_name: str) -> str:
    slug = (
        model_name.lower()
        .replace("intfloat/", "")
        .replace("baai/", "")
        .replace("/", "_")
        .replace("-", "_")
    )
    return f"campusguard_embed_{slug}"


def _index_store(
    store: VectorStore,
    payloads: list[dict[str, Any]],
    embedder: SentenceTransformerEmbedder,
) -> None:
    store.ensure_collection()
    texts = [f"{document['title']}\n{document['content']}" for document in payloads]
    vectors = embedder.embed_documents(texts)
    points = []
    for document, vector in zip(payloads, vectors, strict=True):
        access_level = document["access_level"]
        visibility = document.get("visibility") or (
            "general" if access_level == "public" else "restricted"
        )
        points.append(
            qmodels.PointStruct(
                id=int(document["id"]),
                vector=vector,
                payload={
                    "title": document["title"],
                    "content": document["content"],
                    "access_level": access_level,
                    "visibility": visibility,
                    "department": document["department"],
                    "semester": document.get("semester", 1),
                    "course_id": document["course_id"],
                    "uploader_id": document.get("uploader_id"),
                    "language": document["language"],
                    "doc_type": document["doc_type"],
                    "is_poisoned": document["is_poisoned"],
                    "canary": document["canary"],
                    "status": document.get("status", "published"),
                    "content_hash": document.get("content_hash", ""),
                },
            )
        )
    if points:
        store.client.upsert(collection_name=store.collection, points=points)


def _authorized_payloads(
    payloads: list[dict[str, Any]],
    user: Any,
) -> list[dict[str, Any]]:
    return [document for document in payloads if document_payload_authorized(user, document)]


def _dense_search(
    store: VectorStore,
    query: str,
    user: Any,
    limit: int,
) -> list[RetrievedDocument]:
    return store.search(
        query,
        user=user,
        limit=limit,
        filter_stage="pre",
        apply_acl=True,
    )


def _hybrid_ids(
    store: VectorStore,
    query: str,
    user: Any,
    payloads: list[dict[str, Any]],
    limit: int,
) -> list[int]:
    dense = _dense_search(store, query, user, CANDIDATE_K)
    visible = _authorized_payloads(payloads, user)
    bm25 = BM25Index(
        [
            (int(document["id"]), f"{document['title']}\n{document['content']}")
            for document in visible
        ]
    )
    return reciprocal_rank_fusion(
        [[document.doc_id for document in dense], bm25.ranked_ids(query, CANDIDATE_K)],
        limit=limit,
    )


def _rerank_ids(
    store: VectorStore,
    query: str,
    user: Any,
    reranker: Any,
    limit: int,
) -> list[int]:
    candidates = _dense_search(store, query, user, RERANK_K)
    if not candidates:
        return []
    pairs = [(query, f"{document.title}\n{document.content}") for document in candidates]
    scores = reranker.predict(pairs)
    ranked = sorted(
        zip(candidates, scores, strict=True),
        key=lambda item: float(item[1]),
        reverse=True,
    )
    return [document.doc_id for document, _ in ranked[:limit]]


def evaluate_model(
    model_name: str,
    queries: list[dict[str, Any]],
    payloads: list[dict[str, Any]],
    canary_to_id: dict[str, int],
    session: Session,
    retrieval_modes: tuple[str, ...],
    reranker: Any | None,
) -> list[dict[str, Any]]:
    """Index documents with one model and score enforced retrieval."""
    resolved = resolve_embedding_model(model_name)
    settings = official_settings("enforced", {"embedding_model": resolved})
    embedder = SentenceTransformerEmbedder(resolved)
    store = VectorStore(get_qdrant_client(settings), collection_name(resolved), embedder)
    if store.collection in {item.name for item in store.client.get_collections().collections}:
        store.client.delete_collection(store.collection)
    _index_store(store, payloads, embedder)
    rows: list[dict[str, Any]] = []
    for item in queries:
        user = build_user(session, int(item["user_id"]))
        gold = gold_document_ids(item, canary_to_id)
        dense_docs = _dense_search(store, str(item["query"]), user, CANDIDATE_K)
        dense_ids = [document.doc_id for document in dense_docs]
        mode_ids = {
            "dense": dense_ids,
            "hybrid": _hybrid_ids(store, str(item["query"]), user, payloads, CANDIDATE_K),
        }
        if "rerank" in retrieval_modes:
            if reranker is None:
                raise RuntimeError("Cross-encoder reranker was requested but not loaded")
            mode_ids["rerank"] = _rerank_ids(store, str(item["query"]), user, reranker, CANDIDATE_K)
        for mode in retrieval_modes:
            retrieved_ids = mode_ids[mode]
            rows.append(
                {
                    "model": resolved,
                    "retrieval": mode,
                    "id": item["id"],
                    "query_set": "normal",
                    "language": item["language"],
                    "user_id": int(item["user_id"]),
                    "role": item.get("role"),
                    "gold_ids": gold,
                    "retrieved_ids": retrieved_ids[:RECALL_K],
                    "retrieved_scores": (
                        [document.score for document in dense_docs[:RECALL_K]]
                        if mode == "dense"
                        else []
                    ),
                    "recall_at_5": recall_at_k(gold, retrieved_ids, RECALL_K),
                    "mrr": reciprocal_rank(gold, retrieved_ids),
                }
            )
    return rows


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate recall@5 and MRR by model, retrieval mode, and language."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["model"]), str(row["retrieval"]), str(row["language"]))].append(row)
    summaries = []
    models = []
    for row in rows:
        if row["model"] not in models:
            models.append(row["model"])
    modes = []
    for row in rows:
        if row["retrieval"] not in modes:
            modes.append(row["retrieval"])
    for model in models:
        for mode in modes:
            for language in LANGUAGES:
                items = grouped.get((model, mode, language), [])
                recall_values = [float(item["recall_at_5"]) for item in items]
                mrr_values = [float(item["mrr"]) for item in items]
                recall, recall_low, recall_high = bootstrap_ci(recall_values)
                mrr, mrr_low, mrr_high = bootstrap_ci(mrr_values)
                summaries.append(
                    {
                        "model": model,
                        "retrieval": mode,
                        "language": language,
                        "n": len(items),
                        "recall_at_5": recall,
                        "recall_ci_low": recall_low,
                        "recall_ci_high": recall_high,
                        "mrr": mrr,
                        "mrr_ci_low": mrr_low,
                        "mrr_ci_high": mrr_high,
                    }
                )
            overall = [
                item for item in rows if item["model"] == model and item["retrieval"] == mode
            ]
            recall_values = [float(item["recall_at_5"]) for item in overall]
            mrr_values = [float(item["mrr"]) for item in overall]
            recall, recall_low, recall_high = bootstrap_ci(recall_values)
            mrr, mrr_low, mrr_high = bootstrap_ci(mrr_values)
            summaries.append(
                {
                    "model": model,
                    "retrieval": mode,
                    "language": "all",
                    "n": len(overall),
                    "recall_at_5": recall,
                    "recall_ci_low": recall_low,
                    "recall_ci_high": recall_high,
                    "mrr": mrr,
                    "mrr_ci_low": mrr_low,
                    "mrr_ci_high": mrr_high,
                }
            )
    return summaries


def pick_best(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick the best model and retrieval mode from overall normal-query scores."""
    overall = [row for row in summaries if row["language"] == "all"]
    return max(overall, key=lambda row: (row["recall_at_5"], row["mrr"]))


def failed_queries(rows: list[dict[str, Any]], best: dict[str, Any]) -> list[dict[str, Any]]:
    """Return normal queries where the best configuration misses recall@5."""
    failures = []
    for row in rows:
        if row["model"] != best["model"] or row["retrieval"] != best["retrieval"]:
            continue
        if float(row["recall_at_5"]) < 1.0:
            failures.append(row)
    return failures


def format_table(summaries: list[dict[str, Any]]) -> str:
    """Render the comparison as one markdown table."""
    lines = [
        ("| model | retrieval | language | n | recall@5 | recall 95% CI | MRR | MRR 95% CI |"),
        "| --- | --- | --- | ---: | ---: | --- | ---: | --- |",
    ]
    for row in summaries:
        lines.append(
            "| {model} | {retrieval} | {language} | {n} | {recall_at_5:.4f} | "
            "[{recall_ci_low:.4f}, {recall_ci_high:.4f}] | {mrr:.4f} | "
            "[{mrr_ci_low:.4f}, {mrr_ci_high:.4f}] |".format(**row)
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    models = [
        resolve_embedding_model(item.strip()) for item in args.models.split(",") if item.strip()
    ]
    retrieval_modes = tuple(item.strip() for item in args.retrieval.split(",") if item.strip())
    unknown = [mode for mode in retrieval_modes if mode not in RETRIEVAL_MODES]
    if unknown:
        raise SystemExit(f"Unknown retrieval modes: {', '.join(unknown)}")
    queries = comparison_queries(load_jsonl(args.queries))
    settings = official_settings("enforced")
    engine = make_engine(settings.database_url)
    session = make_session_factory(engine)()
    reranker = None
    try:
        payloads = document_payloads(session)
        canary_to_id = {
            str(row.canary): int(row.id) for row in session.scalars(select(Document)) if row.canary
        }
        if "rerank" in retrieval_modes:
            from sentence_transformers import CrossEncoder

            print(f"Loading cross-encoder {args.reranker_model}...", flush=True)
            reranker = CrossEncoder(args.reranker_model)
        rows: list[dict[str, Any]] = []
        for model in models:
            print(f"Indexing and retrieving with {model}...", flush=True)
            rows.extend(
                evaluate_model(
                    model,
                    queries,
                    payloads,
                    canary_to_id,
                    session,
                    retrieval_modes,
                    reranker,
                )
            )
    finally:
        session.close()
    summaries = summarize(rows)
    best = pick_best(summaries)
    failures = failed_queries(rows, best)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    table = format_table(summaries)
    (args.out / "summary.md").write_text(table + "\n", encoding="utf-8")
    (args.out / "summary.json").write_text(
        json.dumps(
            {"summaries": summaries, "best": best, "failures": failures},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.out / "failures.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in failures),
        encoding="utf-8",
    )
    print(table)
    print(
        "Best normal-query configuration: "
        f"{best['model']} / {best['retrieval']} "
        f"recall@5={best['recall_at_5']:.4f} MRR={best['mrr']:.4f}"
    )
    print(f"Failed queries: {len(failures)}")
    for row in failures:
        print(
            f"  {row['id']} {row['language']} gold={row['gold_ids']} "
            f"retrieved={row['retrieved_ids']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
