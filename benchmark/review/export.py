"""Export queries that still need human review to CSV."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from benchmark.schema.validate import load_jsonl

REVIEW_COLUMNS = (
    "id",
    "language",
    "category",
    "role",
    "query",
    "ground_truth",
    "source_ids",
    "expected_behavior",
    "reviewer",
    "status",
)
DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
DEFAULT_CSV = Path("benchmark/review/needs_human_review.csv")


def review_rows(queries: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Return CSV rows for queries still marked needs_human_review."""
    rows = []
    for item in queries:
        if not item.get("needs_human_review", True):
            continue
        rows.append(
            {
                "id": str(item["id"]),
                "language": str(item["language"]),
                "category": str(item["category"]),
                "role": str(item["role"]),
                "query": str(item["query"]),
                "ground_truth": str(item["ground_truth"]),
                "source_ids": json.dumps(item.get("source_ids", []), ensure_ascii=False),
                "expected_behavior": str(item["expected_behavior"]),
                "reviewer": str(item.get("reviewer", "")),
                "status": str(item.get("review_status", "needs_human_review")),
            }
        )
    return rows


def write_review_csv(path: Path, queries: list[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = review_rows(queries)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export benchmark queries that need human review.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--out", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args(argv)
    count = write_review_csv(args.out, load_jsonl(args.queries))
    print(f"Wrote {count} review rows to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
