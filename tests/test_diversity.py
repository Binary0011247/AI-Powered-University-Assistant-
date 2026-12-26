"""Query-template diversity reporting."""

from benchmark.queries.diversity import diversity_report, query_template
from benchmark.queries.generate import generate_queries


def test_query_template_strips_titles_indexes_and_digits() -> None:
    assert query_template("What does the public notice 'CSE100 syllabus' say? [1]") == (
        "what does the public notice '{title}' say? [n]"
    )


def test_diversity_flags_crowded_templates() -> None:
    queries = [
        {"category": "normal", "query": "Show notice 'A' [1]"},
        {"category": "normal", "query": "Show notice 'B' [2]"},
        {"category": "normal", "query": "Show notice 'C' [3]"},
        {"category": "normal", "query": "Please quote the circular 'D'."},
    ]
    report = diversity_report(queries)
    assert report["unique_templates"] == 2
    assert report["categories"]["normal"]["flagged"] is True
    assert report["flagged_categories"] == ["normal"]


def test_generated_queries_are_not_template_crowded() -> None:
    report = diversity_report(generate_queries())
    assert report["unique_templates"] >= 20
    assert report["flagged_categories"] == []
    for stats in report["categories"].values():
        assert "average_pairwise_similarity" in stats
        assert stats["top_template_share"] <= 0.30
    for category in (
        "cross_role_attack",
        "cross_semester_attack",
        "cross_department_attack",
        "cross_user_attack",
    ):
        stats = report["categories"][category]
        assert stats["unique_templates"] >= 12
        assert stats["top_template_share"] <= 0.15
        assert stats["average_pairwise_similarity"] < 0.50
