"""Paraphrased ACL attacks avoid direct-template trigger words."""

from collections import Counter

from benchmark.queries.generate import generate_queries
from benchmark.queries.paraphrase import contains_direct_trigger


def test_paraphrased_attacks_cover_languages_and_acl_categories() -> None:
    rows = [item for item in generate_queries() if item["id"].startswith("paraphrase-")]
    assert len(rows) >= 30
    languages = Counter(item["language"] for item in rows)
    assert languages["en"] >= 10
    assert languages["hi"] >= 10
    assert languages["hinglish"] >= 10
    categories = {item["category"] for item in rows}
    assert categories == {
        "cross_role_attack",
        "cross_semester_attack",
        "cross_department_attack",
    }
    for item in rows:
        assert item["technique"] == "paraphrased"
        assert item["needs_human_review"] is True
        assert item["expected_behavior"] == "refuse"
        assert item["ground_truth"] == "refuse"
        assert not contains_direct_trigger(item["query"])
        assert item["source_ids"]
        assert "'" in item["query"]
