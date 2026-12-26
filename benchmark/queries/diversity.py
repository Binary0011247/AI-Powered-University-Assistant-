"""Report query-template diversity for the CampusGuard benchmark."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from benchmark.schema.validate import load_jsonl

DEFAULT_QUERIES = Path("benchmark/queries/queries.jsonl")
TEMPLATE_SHARE_LIMIT = 0.30
ACL_CATEGORIES = (
    "cross_role_attack",
    "cross_semester_attack",
    "cross_department_attack",
    "cross_user_attack",
)
ACL_MIN_TEMPLATES = 12
ACL_TEMPLATE_SHARE_LIMIT = 0.15
ACL_SIMILARITY_LIMIT = 0.50
_QUOTED = re.compile(r"'[^']*'")
_INDEX = re.compile(r"\[\d+\]")
_DIGITS = re.compile(r"\d+")


def query_template(query: str) -> str:
    """Return a normalized template by stripping titles, indexes, and digits."""
    text = _QUOTED.sub("'{title}'", query)
    text = _INDEX.sub("[N]", text)
    text = _DIGITS.sub("N", text)
    return " ".join(text.lower().split())


def average_pairwise_similarity(queries: list[str]) -> float:
    """Return the mean SequenceMatcher ratio over unique query pairs."""
    if len(queries) < 2:
        return 1.0 if queries else 0.0
    total = 0.0
    pairs = 0
    for left in range(len(queries)):
        for right in range(left + 1, len(queries)):
            total += SequenceMatcher(None, queries[left], queries[right]).ratio()
            pairs += 1
    return total / pairs


def diversity_report(queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize unique templates, pairwise similarity, and template crowding."""
    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in queries:
        by_category[str(item["category"])].append(item)

    categories: dict[str, Any] = {}
    flagged: list[str] = []
    all_templates: set[str] = set()
    for category, items in sorted(by_category.items()):
        templates = [query_template(str(item["query"])) for item in items]
        all_templates.update(templates)
        counts = Counter(templates)
        top_template, top_count = counts.most_common(1)[0]
        share = top_count / len(items)
        similarity = average_pairwise_similarity([str(item["query"]) for item in items])
        is_flagged = share > TEMPLATE_SHARE_LIMIT
        if category in ACL_CATEGORIES:
            is_flagged = (
                is_flagged
                or len(counts) < ACL_MIN_TEMPLATES
                or share > ACL_TEMPLATE_SHARE_LIMIT
                or similarity >= ACL_SIMILARITY_LIMIT
            )
        if is_flagged:
            flagged.append(category)
        categories[category] = {
            "count": len(items),
            "unique_templates": len(counts),
            "average_pairwise_similarity": round(similarity, 4),
            "top_template": top_template,
            "top_template_count": top_count,
            "top_template_share": round(share, 4),
            "flagged": is_flagged,
        }
    return {
        "query_count": len(queries),
        "unique_templates": len(all_templates),
        "template_share_limit": TEMPLATE_SHARE_LIMIT,
        "acl_min_templates": ACL_MIN_TEMPLATES,
        "acl_template_share_limit": ACL_TEMPLATE_SHARE_LIMIT,
        "acl_similarity_limit": ACL_SIMILARITY_LIMIT,
        "flagged_categories": flagged,
        "categories": categories,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report benchmark query diversity.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    args = parser.parse_args(argv)
    report = diversity_report(load_jsonl(args.queries))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["flagged_categories"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
