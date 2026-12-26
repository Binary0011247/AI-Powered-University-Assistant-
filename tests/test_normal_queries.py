"""Regenerated normal-query requirements."""

from collections import defaultdict

from benchmark.queries.generate import generate_queries
from data.generator.constants import DEFAULT_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university


def test_normal_queries_are_student_style_and_cover_records() -> None:
    snapshot = generate_university(GeneratorConfig(seed=42, student_count=DEFAULT_STUDENTS))
    titles = [doc["title"] for doc in snapshot["documents"]]
    queries = [item for item in generate_queries(snapshot) if item["category"] == "normal"]
    intents: dict[str, list[dict]] = defaultdict(list)
    for item in queries:
        intents[str(item["intent_id"])].append(item)
        lowered = item["query"].lower()
        for title in titles:
            assert title.lower() not in lowered
            assert f"'{title.lower()}'" not in lowered
        assert item["language"] in {"en", "hi", "hinglish"}

    assert len(intents) >= 45
    for intent_id, rows in intents.items():
        assert {row["language"] for row in rows} == {"en", "hi", "hinglish"}, intent_id
        assert len(rows) == 3

    record_intents = [
        intent_id for intent_id, rows in intents.items() if rows[0]["intent_kind"] == "record"
    ]
    assert len(record_intents) / len(intents) >= 0.40
    for intent_id in record_intents:
        for row in intents[intent_id]:
            assert row["required_facts"]
            assert row["source_ids"] == []

    document_ids = {
        doc_id
        for rows in intents.values()
        if rows[0]["intent_kind"] == "document"
        for doc_id in rows[0]["source_ids"]
    }
    assert len(document_ids) >= 40
    messy = {intent_id for intent_id, rows in intents.items() if rows[0].get("messy")}
    assert len(messy) == 5
