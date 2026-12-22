"""Seeded students span semesters 1-8 and courses have matching rows."""

from data.generator.constants import MAX_SEMESTER, MIN_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university


def test_seeded_students_span_semesters_one_through_eight() -> None:
    snapshot = generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))
    semesters = {row["current_semester"] for row in snapshot["students"]}
    assert MAX_SEMESTER == 8
    assert semesters == set(range(1, 9))

    students_by_id = {row["user_id"]: row for row in snapshot["students"]}
    documents_by_course: dict[int, list[dict]] = {}
    for document in snapshot["documents"]:
        if document["course_id"] is None:
            continue
        documents_by_course.setdefault(document["course_id"], []).append(document)

    enrollments_by_course: dict[int, list[dict]] = {}
    for enrollment in snapshot["enrollments"]:
        enrollments_by_course.setdefault(enrollment["course_id"], []).append(enrollment)

    for course in snapshot["courses"]:
        course_docs = documents_by_course.get(course["id"], [])
        assert course_docs, f"course {course['code']} has no documents"
        assert any(doc["semester"] == course["semester"] for doc in course_docs)
        enrolled = enrollments_by_course.get(course["id"], [])
        assert enrolled, f"course {course['code']} has no students"
        assert any(
            students_by_id[row["student_id"]]["current_semester"] == course["semester"]
            for row in enrolled
        )
