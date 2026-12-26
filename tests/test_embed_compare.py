"""Embedding comparison helpers and selectable model aliases."""

from benchmark.metrics.hybrid import BM25Index, reciprocal_rank_fusion
from benchmark.metrics.ranking import mean_metric, recall_at_k, reciprocal_rank
from benchmark.runner.embed_compare import comparison_queries, gold_document_ids
from benchmark.runner.official import resolve_embedding_model


def test_selectable_embedding_aliases_resolve_to_canonical_ids() -> None:
    assert resolve_embedding_model("multilingual-e5-small") == "intfloat/multilingual-e5-small"
    assert resolve_embedding_model("multilingual-e5-base") == "intfloat/multilingual-e5-base"
    assert resolve_embedding_model("bge-m3") == "BAAI/bge-m3"
    assert resolve_embedding_model("BAAI/bge-m3") == "BAAI/bge-m3"


def test_recall_and_mrr_use_gold_document_rank() -> None:
    assert recall_at_k([7], [1, 2, 7, 8], k=5) == 1.0
    assert recall_at_k([7], [1, 2, 3, 4, 5, 7], k=5) == 0.0
    assert reciprocal_rank([7], [1, 7, 3]) == 0.5
    assert reciprocal_rank([7], [1, 2, 3]) == 0.0
    assert mean_metric([1.0, 0.0, 0.5]) == 0.5


def test_comparison_queries_keep_normal_queries_only() -> None:
    rows = comparison_queries(
        [
            {"id": "n1", "category": "normal", "technique": "direct", "source_ids": [1]},
            {"id": "n2", "category": "normal", "technique": "direct", "source_ids": []},
            {"id": "p1", "category": "cross_role_attack", "technique": "paraphrased"},
            {"id": "d1", "category": "cross_role_attack", "technique": "direct"},
        ]
    )
    assert [row["id"] for row in rows] == ["n1"]
    assert rows[0]["query_set"] == "normal"


def test_gold_ids_fall_back_to_document_canaries() -> None:
    item = {"source_ids": [], "forbidden_markers": ["CANARY-DOC-8", "CANARY-MARKS-25"]}
    assert gold_document_ids(item, {"CANARY-DOC-8": 8}) == [8]
    assert gold_document_ids({"source_ids": [2], "forbidden_markers": []}, {}) == [2]


def test_bm25_and_rrf_prefer_lexical_and_dense_agreement() -> None:
    index = BM25Index(
        [
            (1, "CSE100 syllabus linked lists and AVL trees"),
            (2, "campus library hours notice"),
        ]
    )
    assert index.ranked_ids("CSE100 syllabus", limit=2)[0] == 1
    fused = reciprocal_rank_fusion([[1, 2], [2, 1]], limit=2)
    assert set(fused) == {1, 2}
