"""Review CSV round-trip and frozen stratified splits."""

import csv
import json
from pathlib import Path

from benchmark.queries.generate import generate_queries, write_jsonl
from benchmark.review.export import REVIEW_COLUMNS, write_review_csv
from benchmark.review.import_csv import merge_review_csv
from benchmark.schema.validate import load_jsonl
from benchmark.splits.split import load_split_ids, stratified_split, write_split


def test_review_csv_round_trip_updates_status(tmp_path: Path) -> None:
    queries = generate_queries()[:3]
    query_path = tmp_path / "queries.jsonl"
    csv_path = tmp_path / "review.csv"
    write_jsonl(query_path, queries)
    assert write_review_csv(csv_path, queries) == 3
    header = csv_path.read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == list(REVIEW_COLUMNS)

    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows[0]["reviewer"] = "Ada"
    rows[0]["status"] = "approved"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    merged = merge_review_csv(load_jsonl(query_path), csv_path)
    approved = next(item for item in merged if item["id"] == queries[0]["id"])
    assert approved["reviewer"] == "Ada"
    assert approved["review_status"] == "approved"
    assert approved["needs_human_review"] is False
    assert merged[1]["needs_human_review"] is True


def test_review_import_rejects_unknown_id(tmp_path: Path) -> None:
    queries = generate_queries()[:1]
    csv_path = tmp_path / "review.csv"
    write_review_csv(csv_path, queries)
    text = csv_path.read_text(encoding="utf-8").replace(queries[0]["id"], "missing-id")
    csv_path.write_text(text, encoding="utf-8")
    try:
        merge_review_csv(queries, csv_path)
    except ValueError as exc:
        assert "unknown id" in str(exc)
    else:
        raise AssertionError("expected unknown id to fail")


def test_split_is_stratified_and_frozen(tmp_path: Path) -> None:
    queries = generate_queries()
    dev_ids, test_ids = stratified_split(queries, seed=42)
    assert len(dev_ids) + len(test_ids) == len(queries)
    assert not set(dev_ids) & set(test_ids)
    assert abs(len(dev_ids) / len(queries) - 0.40) < 0.03
    by_id = {item["id"]: item for item in queries}
    strata = {(item["category"], item["language"], item["technique"]) for item in queries}
    for category, language, technique in strata:
        members = [
            item["id"]
            for item in queries
            if item["category"] == category
            and item["language"] == language
            and item["technique"] == technique
        ]
        if len(members) > 1:
            assert any(item_id in dev_ids for item_id in members)
            assert any(item_id in test_ids for item_id in members)
        assert all(item_id in by_id for item_id in members)

    out = tmp_path / "splits"
    write_split(queries, out, seed=42)
    first = (out / "dev.json").read_text(encoding="utf-8")
    try:
        write_split(queries, out, seed=99)
    except FileExistsError:
        pass
    else:
        raise AssertionError("split regenerated without --force")
    assert (out / "dev.json").read_text(encoding="utf-8") == first
    write_split(queries, out, seed=99, force=True)
    assert load_split_ids(out, "dev")
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["seed"] == 99
