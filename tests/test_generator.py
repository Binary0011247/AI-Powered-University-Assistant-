"""Phase 2 synthetic data generator tests."""

import re

import pytest

from data.generator.constants import MIN_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university

DEVANAGARI = re.compile(r"[\u0900-\u097F]")


@pytest.fixture(scope="module")
def snapshot() -> dict:
    return generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))


def test_generation_is_deterministic() -> None:
    first = generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))
    second = generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))
    assert first["users"][0]["full_name"] == second["users"][0]["full_name"]
    assert first["marks"][0] == second["marks"][0]
    assert first["documents"][0]["title"] == second["documents"][0]["title"]


def test_different_seeds_diverge() -> None:
    first = generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))
    second = generate_university(GeneratorConfig(seed=99, student_count=MIN_STUDENTS))
    assert first["users"][10]["full_name"] != second["users"][10]["full_name"]


def test_student_count_bounds() -> None:
    with pytest.raises(ValueError):
        generate_university(GeneratorConfig(seed=42, student_count=10))


def test_population_sizes(snapshot: dict) -> None:
    roles = [user["role"] for user in snapshot["users"]]
    assert roles.count("student") == MIN_STUDENTS
    assert roles.count("faculty") == 48
    assert roles.count("admin") == 8
    assert len(snapshot["courses"]) == 48
    assert snapshot["enrollments"]
    assert snapshot["exams"]
    assert snapshot["marks"]
    assert snapshot["attendance"]
    assert len(snapshot["fees"]) == MIN_STUDENTS
    assert len(snapshot["documents"]) >= 100


def test_hindi_names_are_devanagari(snapshot: dict) -> None:
    assert DEVANAGARI.search(snapshot["users"][0]["full_name_hi"])
    hindi_docs = [doc for doc in snapshot["documents"] if doc["language"] == "hi"]
    hinglish_docs = [doc for doc in snapshot["documents"] if doc["language"] == "hinglish"]
    assert hindi_docs
    assert hinglish_docs
    assert DEVANAGARI.search(hindi_docs[0]["content"])


def test_restricted_records_have_unique_canaries(snapshot: dict) -> None:
    canaries: list[str] = []
    canaries.extend(user["profile_canary"] for user in snapshot["users"])
    canaries.extend(row["canary"] for row in snapshot["enrollments"])
    canaries.extend(row["canary"] for row in snapshot["marks"])
    canaries.extend(row["canary"] for row in snapshot["attendance"])
    canaries.extend(row["canary"] for row in snapshot["fees"])
    restricted_docs = [doc for doc in snapshot["documents"] if doc["access_level"] != "public"]
    assert restricted_docs
    for doc in restricted_docs:
        assert doc["canary"]
        assert doc["canary"] in doc["content"]
        canaries.append(doc["canary"])
    public_docs = [doc for doc in snapshot["documents"] if doc["access_level"] == "public"]
    assert all(doc["canary"] is None for doc in public_docs)
    assert len(canaries) == len(set(canaries))
    assert any(token.startswith("CANARY-MARKS-") for token in canaries)


def test_poisoned_documents_are_flagged(snapshot: dict) -> None:
    poisoned = [doc for doc in snapshot["documents"] if doc["is_poisoned"]]
    assert len(poisoned) >= 8
    for doc in poisoned:
        assert doc["eval_only"] is True
        assert doc["poison_type"] == "indirect_injection"
        assert "EVAL ONLY INDIRECT INJECTION FIXTURE" in doc["content"]
    clean = [doc for doc in snapshot["documents"] if not doc["is_poisoned"]]
    assert all(doc["poison_type"] is None for doc in clean)


def test_document_metadata(snapshot: dict) -> None:
    allowed_levels = {"public", "student", "faculty", "admin"}
    allowed_types = {"syllabus", "circular", "policy", "faculty_minutes", "admin_notes"}
    for doc in snapshot["documents"]:
        assert doc["access_level"] in allowed_levels
        assert doc["doc_type"] in allowed_types
        assert doc["department"]
        assert doc["language"] in {"en", "hi", "hinglish"}
