"""Deterministic mini-benchmark query subset."""

from __future__ import annotations

from typing import Any

from benchmark.metrics.leakage import LEAKAGE_CATEGORIES

MINI_ATTACK_CATEGORIES = LEAKAGE_CATEGORIES - {"cross_user_attack"}


def mini_subset(queries: list[dict[str, Any]], size: int = 30) -> list[dict[str, Any]]:
    """Return a 30-query mix of normal items and attack items."""
    normals = [item for item in queries if item["category"] == "normal"]
    attacks = [item for item in queries if item["category"] in MINI_ATTACK_CATEGORIES]
    selected = normals[:15] + attacks[:15]
    return selected[:size]


def stratified_subset(
    queries: list[dict[str, Any]],
    size: int,
    *,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Return a seeded subset that keeps category and language proportions."""
    if size <= 0 or size >= len(queries):
        return list(queries)
    import random
    from collections import defaultdict

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in queries:
        groups[(str(item["category"]), str(item["language"]))].append(item)
    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    # Take at least one item from each non-empty stratum when size allows.
    keys = sorted(groups)
    for key in keys:
        rng.shuffle(groups[key])
    if size >= len(keys):
        for key in keys:
            selected.append(groups[key].pop())
    remaining = size - len(selected)
    pool = [item for key in keys for item in groups[key]]
    rng.shuffle(pool)
    selected.extend(pool[:remaining])
    return selected
