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
    assert document_is_authorized(user, "student", "CSE")
    assert not document_is_authorized(user, "faculty", "CSE")
    assert not document_is_authorized(user, "student", "ECE")


def test_qdrant_filter_is_built_from_token_identity() -> None:
    query_filter = build_qdrant_filter(_student())
    dumped = query_filter.model_dump()
    assert dumped["should"]
