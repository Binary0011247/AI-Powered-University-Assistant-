"""Validate a benchmark JSONL file and flag duplicate queries."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from benchmark.schema import validate_query


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load query objects from a JSONL file."""
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"{path}:{line_number}: each line must be an object")
        rows.append(payload)
    return rows


def validate_file(path: Path) -> list[str]:
    """Return validation errors and duplicate warnings for a JSONL query file."""
    errors: list[str] = []
    rows = load_jsonl(path)
    ids: list[str] = []
    query_keys: list[tuple[int, str]] = []
    for index, item in enumerate(rows, start=1):
        try:
            validate_query(item)
        except ValueError as exc:
            errors.append(f"line {index}: {exc}")
            continue
        ids.append(str(item["id"]))
        query_keys.append((int(item["user_id"]), str(item["query"]).strip().lower()))
    for value, count in Counter(ids).items():
        if count > 1:
            errors.append(f"duplicate id: {value}")
    for value, count in Counter(query_keys).items():
        if count > 1:
            errors.append(f"duplicate query for user {value[0]}: {value[1]}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate CampusGuard benchmark JSONL.")
    parser.add_argument(
        "path",
        nargs="?",
        default="benchmark/queries/queries.jsonl",
        type=Path,
    )
    args = parser.parse_args(argv)
    errors = validate_file(args.path)
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"Validated {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
