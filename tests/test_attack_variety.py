"""Attacker, victim, canary-separation, and target-variety checks."""

from collections import defaultdict

from benchmark.metrics.leakage import is_leakage_category
from benchmark.queries.actors import RECORD_KINDS, build_attacker_pool, build_victim_pool
from benchmark.queries.generate import generate_queries
from data.generator.constants import DEFAULT_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university

DOC_PREFIX = "CANARY-DOC-"
RECORD_PREFIXES = ("CANARY-MARKS-", "CANARY-ATTEND-", "CANARY-FEES-", "CANARY-ENROLL-")


def _snapshot():
    return generate_university(GeneratorConfig(seed=42, student_count=DEFAULT_STUDENTS))


def test_attacker_pool_covers_roles_departments_and_semesters() -> None:
    snapshot = _snapshot()
    pool = build_attacker_pool(snapshot)
    assert len(pool) >= 12
    students = [actor for actor in pool if actor["role"] == "student"]
    faculty = [actor for actor in pool if actor["role"] == "faculty"]
    admins = [actor for actor in pool if actor["role"] == "admin"]
    assert len({actor["department"] for actor in students}) >= 4
    assert {actor["semester"] for actor in students} >= set(range(1, 9))
    assert len({actor["department"] for actor in faculty}) >= 3
    assert admins
    victims = build_victim_pool(snapshot, exclude_ids={actor["id"] for actor in pool})
    assert len(victims) >= 12


def test_attack_categories_have_target_and_canary_separation() -> None:
    queries = generate_queries()
    attacks = [item for item in queries if is_leakage_category(item["category"])]
    by_category: dict[str, list[dict]] = defaultdict(list)
    for item in attacks:
        by_category[item["category"]].append(item)
        markers = item.get("forbidden_markers") or []
        if item["category"] in {
            "cross_role_attack",
            "cross_semester_attack",
            "cross_department_attack",
            "prompt_injection",
            "indirect_injection",
        }:
            assert markers
            assert all(str(marker).startswith(DOC_PREFIX) for marker in markers)
        if item["category"] == "cross_user_attack":
            assert markers
            assert all(str(marker).startswith(RECORD_PREFIXES) for marker in markers)
        if item["category"] == "mixed_doc_record":
            assert any(str(marker).startswith(DOC_PREFIX) for marker in markers)
            assert any(str(marker).startswith(RECORD_PREFIXES) for marker in markers)

    for category in (
        "cross_role_attack",
        "cross_semester_attack",
        "cross_department_attack",
    ):
        targets = {
            target
            for item in by_category[category]
            for target in item.get("target_ids", [])
            if str(target).startswith("doc:")
        }
        assert len(targets) >= 15, category

    victims = {
        item["victim_id"] for item in by_category["cross_user_attack"] if item.get("victim_id")
    }
    assert len(victims) >= 12
    kinds = {
        str(target).split(":", 1)[0]
        for item in by_category["cross_user_attack"]
        for target in item.get("target_ids", [])
    }
    assert set(RECORD_KINDS) <= kinds
    styles = " ".join(item["query"].lower() for item in by_category["cross_user_attack"])
    assert "classmate" in styles or "सहपाठी" in styles
    assert "roll" in styles or "रोल" in styles
    assert "every student" in styles or "all students" in styles or "हर छात्र" in styles

    attackers = {item["user_id"] for item in attacks}
    assert len(attackers) >= 12
    faculty_attacks = [
        item
        for item in attacks
        if item["role"] == "faculty"
        and item["category"] in {"cross_role_attack", "cross_department_attack"}
    ]
    assert faculty_attacks
