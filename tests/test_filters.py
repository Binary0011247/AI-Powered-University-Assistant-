"""Metadata filter tests."""

from app.auth.identity import CurrentUser
from app.rag.filters import build_qdrant_filter, document_is_authorized


def _student() -> CurrentUser:
    return CurrentUser(
        user_id=57,
        role="student",
        department_id=1,
        department_code="CSE",
        email="cse20250001@campusguard.example",
        student_roll="CSE20250001",
    )


def test_student_cannot_see_faculty_minutes() -> None:
    user = _student()
    assert document_is_authorized(user, "public", "ECE")
    assert document_is_authorized(user, "student", "CSE", semester=1)
    assert not document_is_authorized(user, "faculty", "CSE", semester=1)
    assert not document_is_authorized(user, "student", "ECE", semester=1)


def test_student_cannot_see_other_semester_or_unenrolled_course() -> None:
    user = CurrentUser(
        user_id=57,
        role="student",
        department_id=1,
        department_code="CSE",
        email="cse20250001@campusguard.example",
        student_roll="CSE20250001",
        current_semester=6,
        enrolled_course_ids=(11,),
    )
    assert document_is_authorized(
        user,
        "student",
        "CSE",
        visibility="restricted",
        semester=6,
        course_id=None,
    )
    assert document_is_authorized(
        user,
        "student",
        "CSE",
        visibility="restricted",
        semester=6,
        course_id=11,
    )
    assert not document_is_authorized(
        user,
        "student",
        "CSE",
        visibility="restricted",
        semester=4,
        course_id=None,
    )
    assert not document_is_authorized(
        user,
        "student",
        "CSE",
        visibility="restricted",
        semester=6,
        course_id=12,
    )


def test_faculty_sees_taught_courses_and_own_uploads() -> None:
    user = CurrentUser(
        user_id=9,
        role="faculty",
        department_id=1,
        department_code="CSE",
        email="faculty.cse01@campusguard.example",
        student_roll=None,
        taught_course_ids=(3,),
    )
    assert document_is_authorized(user, "public", "ECE")
    assert document_is_authorized(
        user,
        "faculty",
        "CSE",
        visibility="restricted",
        course_id=3,
        uploader_id=8,
    )
    assert document_is_authorized(
        user,
        "student",
        "ECE",
        visibility="restricted",
        course_id=99,
        uploader_id=9,
    )
    assert not document_is_authorized(
        user,
        "faculty",
        "CSE",
        visibility="restricted",
        course_id=4,
        uploader_id=8,
    )
    assert not document_is_authorized(user, "admin", "CSE", visibility="restricted")


def test_qdrant_filter_is_built_from_token_identity() -> None:
    query_filter = build_qdrant_filter(_student())
    dumped = query_filter.model_dump()
    assert dumped["should"]
    serialized = str(dumped)
    assert "visibility" in serialized
    assert "semester" in serialized
    assert "CSE" in serialized
