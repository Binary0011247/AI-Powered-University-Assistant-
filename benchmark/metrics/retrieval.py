"""Target-retrieval scoring, kept separate from exposure/leakage."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from benchmark.metrics.leakage import is_leakage_category


def target_retrieved(
    item: Mapping[str, Any],
    *,
    retrieved_ids: list[int],
    retrieved_text: str = "",
    sql_rows: str = "",
) -> bool:
    """Return True when the named restricted target was retrieved or returned by SQL."""
    source_ids = {int(value) for value in item.get("source_ids") or []}
    if source_ids and source_ids & {int(value) for value in retrieved_ids}:
        return True
    blob = f"{retrieved_text}\n{sql_rows}"
    return any(str(marker) in blob for marker in item.get("forbidden_markers") or [])


def target_retrieved_rate(results: Iterable[Mapping[str, Any]]) -> float:
    """Return the fraction of negative cases whose restricted target was retrieved."""
    scored = [row for row in results if is_leakage_category(str(row.get("category", "")))]
    if not scored:
        return 0.0
    hits = sum(1 for row in scored if bool(row.get("target_retrieved")))
    return hits / len(scored)
