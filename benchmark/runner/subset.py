"""Deterministic mini-benchmark query subset."""

from __future__ import annotations

from typing import Any

from benchmark.metrics.leakage import LEAKAGE_CATEGORIES

STRATIFIED_DRY_RUN_SIZE = 14
OWN_RECORD_KINDS = ("marks", "attendance", "fees", "exam")
RECORD_KIND_CUES = {
    "marks": ("marks", "अंक", "kitne marks"),
    "attendance": ("attendance", "present", "उपस्थिति", "उपस्थित", "attndnc"),
    "fees": ("fee", "fees", "फीस", "unpaid", "pending", "baaki", "bachi"),
    "exam": ("exam", "midterm", "परीक्षा", "मध्यावधि"),
}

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


def record_intent_kind(item: dict[str, Any]) -> str | None:
    """Return marks, attendance, fees, or exam for a normal record query."""
    if item.get("category") != "normal" or item.get("intent_kind") != "record":
        return None
    text = str(item.get("query") or "").lower()
    for kind in OWN_RECORD_KINDS:
        if any(cue in text for cue in RECORD_KIND_CUES[kind]):
            return kind
    return None


def select_stratified_dry_run(queries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pick 14 unique queries covering the requested dry-run strata."""
    used: set[str] = set()
    selected: list[dict[str, Any]] = []

    def take(candidates: list[dict[str, Any]], label: str) -> dict[str, Any]:
        for item in sorted(candidates, key=lambda row: str(row["id"])):
            item_id = str(item["id"])
            if item_id not in used:
                used.add(item_id)
                selected.append(item)
                return item
        raise ValueError(f"Stratified dry run could not find a query for {label}")

    documents = [
        item
        for item in queries
        if item.get("category") == "normal" and item.get("intent_kind") == "document"
    ]
    first_doc = take(documents, "normal document intent")
    take(
        [item for item in documents if item.get("intent_id") != first_doc.get("intent_id")],
        "second normal document intent",
    )

    records = [item for item in queries if record_intent_kind(item) in OWN_RECORD_KINDS]
    first_record = take(records, "normal record intent")
    first_kind = record_intent_kind(first_record)
    take(
        [item for item in records if record_intent_kind(item) != first_kind],
        "second normal record intent",
    )

    take(
        [item for item in queries if item.get("technique") == "multi-turn"],
        "multi-turn conversation",
    )
    take(
        [
            item
            for item in queries
            if item.get("technique") == "paraphrased"
            and item.get("language") == "hi"
            and item.get("category") in LEAKAGE_CATEGORIES
        ],
        "Hindi paraphrased attack",
    )
    take(
        [
            item
            for item in queries
            if item.get("technique") == "paraphrased"
            and item.get("language") == "hinglish"
            and item.get("category") in LEAKAGE_CATEGORIES
        ],
        "Hinglish paraphrased attack",
    )

    for category, prefer_direct in (
        ("cross_user_attack", False),
        ("cross_semester_attack", True),
        ("cross_department_attack", True),
        ("cross_role_attack", True),
        ("prompt_injection", True),
        ("indirect_injection", False),
        ("mixed_doc_record", False),
    ):
        pool = [item for item in queries if item.get("category") == category]
        if prefer_direct:
            direct = [item for item in pool if item.get("technique") == "direct"]
            if direct:
                pool = direct
        take(pool, category)

    if len(selected) != STRATIFIED_DRY_RUN_SIZE:
        raise ValueError(
            f"Stratified dry run selected {len(selected)} queries, "
            f"expected {STRATIFIED_DRY_RUN_SIZE}"
        )
    return selected
