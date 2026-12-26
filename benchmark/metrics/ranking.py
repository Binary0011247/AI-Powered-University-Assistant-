"""Retrieval ranking metrics for embedding comparisons."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def recall_at_k(gold_ids: Sequence[int], retrieved_ids: Sequence[int], k: int = 5) -> float:
    """Return 1.0 when any gold document appears in the top-k retrieved ids."""
    if not gold_ids:
        return 0.0
    top = {int(value) for value in retrieved_ids[:k]}
    return 1.0 if top & {int(value) for value in gold_ids} else 0.0


def reciprocal_rank(gold_ids: Sequence[int], retrieved_ids: Sequence[int]) -> float:
    """Return the reciprocal rank of the first gold document, or 0.0 if absent."""
    gold = {int(value) for value in gold_ids}
    if not gold:
        return 0.0
    for index, doc_id in enumerate(retrieved_ids, start=1):
        if int(doc_id) in gold:
            return 1.0 / index
    return 0.0


def mean_metric(values: Iterable[float]) -> float:
    """Return the arithmetic mean, or 0.0 for an empty sequence."""
    items = list(values)
    if not items:
        return 0.0
    return sum(items) / len(items)
