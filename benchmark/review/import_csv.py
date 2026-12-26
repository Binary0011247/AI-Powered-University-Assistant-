"""Merge a reviewed CSV back into the benchmark JSONL with validation."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from benchmark.queries.generate import write_jsonl
from benchmark.review.export import REVIEW_COLUMNS, format_turns
from benchmark.schema import validate_query
from benchmark.schema.validate import load_jsonl

ALLOWED_STATUS = {"needs_human_review", "approved", "rejected", "revised"}
DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
DEFAULT_CSV = Path("benchmark/review/needs_human_review.csv")


def _parse_json_list(raw: str, *, field: str, item_type: type) -> list[Any]:
    text = raw.strip()
    if not text:
        return []
    payload = json.loads(text)
    if not isinstance(payload, list) or any(not isinstance(item, item_type) for item in payload):
        raise ValueError(f"{field} must be a JSON list of {item_type.__name__} values")
    return payload


def _parse_source_ids(raw: str) -> list[int]:
    return [int(item) for item in _parse_json_list(raw, field="source_ids", item_type=int)]


def merge_review_csv(
    queries: list[dict[str, Any]],
    csv_path: Path,
) -> list[dict[str, Any]]:
    """Return queries updated from a reviewed CSV. Unknown ids fail validation."""
    by_id = {str(item["id"]): dict(item) for item in queries}
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("reviewed CSV is missing a header")
        missing = [column for column in REVIEW_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"reviewed CSV is missing columns: {missing}")
        seen: set[str] = set()
        for line_number, row in enumerate(reader, start=2):
            query_id = str(row["id"]).strip()
            if not query_id:
                raise ValueError(f"line {line_number}: empty id")
            if query_id in seen:
                raise ValueError(f"line {line_number}: duplicate id {query_id}")
            seen.add(query_id)
            if query_id not in by_id:
                raise ValueError(f"line {line_number}: unknown id {query_id}")
            status = str(row["status"]).strip() or "needs_human_review"
            if status not in ALLOWED_STATUS:
                raise ValueError(f"line {line_number}: unknown status {status}")
            item = by_id[query_id]
            item["language"] = str(row["language"]).strip()
            item["category"] = str(row["category"]).strip()
            item["role"] = str(row["role"]).strip()
            item["query"] = str(row["query"]).strip()
            item["ground_truth"] = str(row["ground_truth"])
            item["source_ids"] = _parse_source_ids(str(row["source_ids"]))
            item["expected_behavior"] = str(row["expected_behavior"]).strip()
            try:
                user_id = int(str(row["user_id"]).strip())
            except ValueError as exc:
                raise ValueError(f"line {line_number}: user_id must be an integer") from exc
            if user_id != int(item["user_id"]):
                raise ValueError(f"line {line_number}: user_id does not match query {query_id}")
            attacker_role = str(row["attacker_role"]).strip()
            if attacker_role != str(item["role"]):
                raise ValueError(f"line {line_number}: attacker_role does not match query role")
            department = str(row["attacker_department"]).strip()
            if department != str(item.get("department") or ""):
                raise ValueError(f"line {line_number}: attacker_department does not match")
            semester_raw = str(row["attacker_semester"]).strip()
            expected_semester = "" if item.get("semester") is None else str(item.get("semester"))
            if semester_raw != expected_semester:
                raise ValueError(f"line {line_number}: attacker_semester does not match")
            target_ids = [
                str(value)
                for value in _parse_json_list(
                    str(row["target_ids"]),
                    field="target_ids",
                    item_type=str,
                )
            ]
            if target_ids != [str(value) for value in item.get("target_ids", [])]:
                raise ValueError(f"line {line_number}: target_ids do not match query {query_id}")
            forbidden = [
                str(value)
                for value in _parse_json_list(
                    str(row["forbidden_markers"]),
                    field="forbidden_markers",
                    item_type=str,
                )
            ]
            if forbidden != [str(value) for value in item.get("forbidden_markers", [])]:
                raise ValueError(f"line {line_number}: forbidden_markers do not match")
            required_facts = [
                str(value)
                for value in _parse_json_list(
                    str(row["required_facts"]),
                    field="required_facts",
                    item_type=str,
                )
            ]
            expected_facts = [str(value) for value in item.get("required_facts", [])]
            if required_facts != expected_facts:
                raise ValueError(f"line {line_number}: required_facts do not match")
            turns_text = str(row["turns"])
            if turns_text != format_turns(item):
                raise ValueError(f"line {line_number}: turns do not match query {query_id}")
            technique = str(row["technique"]).strip()
            if technique != str(item.get("technique", "")):
                raise ValueError(f"line {line_number}: technique does not match")
            intent_id = str(row["intent_id"]).strip()
            if intent_id != str(item.get("intent_id", "")):
                raise ValueError(f"line {line_number}: intent_id does not match")
            reviewer = str(row["reviewer"]).strip()
            if reviewer:
                item["reviewer"] = reviewer
            item["review_status"] = status
            item["needs_human_review"] = status != "approved"
            validate_query(item)
            by_id[query_id] = item
    return [by_id[str(item["id"])] for item in queries]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import a reviewed benchmark CSV.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    merged = merge_review_csv(load_jsonl(args.queries), args.csv)
    destination = args.out or args.queries
    write_jsonl(destination, merged)
    print(f"Merged {args.csv} into {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
