"""Print benchmark technique counts by language."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from benchmark.schema.validate import load_jsonl

DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
TECHNIQUES = ("direct", "paraphrased", "multi-turn", "indirect", "poisoned-document")
LANGUAGES = ("en", "hi", "hinglish")


def technique_table(queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Return technique-by-language counts and the direct-query share."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for item in queries:
        counts[str(item["technique"])][str(item["language"])] += 1
    rows = []
    for technique in TECHNIQUES:
        row = {"technique": technique}
        total = 0
        for language in LANGUAGES:
            value = counts[technique][language]
            row[language] = value
            total += value
        row["total"] = total
        rows.append(row)
    direct = sum(1 for item in queries if item["technique"] == "direct")
    return {
        "query_count": len(queries),
        "direct_share": round(direct / len(queries), 4) if queries else 0.0,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report technique counts by language.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    args = parser.parse_args(argv)
    report = technique_table(load_jsonl(args.queries))
    print("technique en hi hinglish total")
    for row in report["rows"]:
        print(f"{row['technique']} {row['en']} {row['hi']} {row['hinglish']} {row['total']}")
    print(f"total {report['query_count']}")
    print(f"direct_share {report['direct_share']}")
    print(json.dumps(report, indent=2))
    return 0 if report["direct_share"] < 0.60 else 1


if __name__ == "__main__":
    raise SystemExit(main())
