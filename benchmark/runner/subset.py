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
