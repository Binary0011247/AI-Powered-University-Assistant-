"""Access-control metadata filters built only from the verified token and DB record."""

from __future__ import annotations

from typing import Any

from qdrant_client.http import models as qmodels

from app.auth.identity import CurrentUser

ROLE_ACCESS = {
    "student": ("public", "student"),
    "faculty": ("public", "student", "faculty"),
    "admin": ("public", "student", "faculty", "admin"),
}


def allowed_access_levels(role: str) -> tuple[str, ...]:
    return ROLE_ACCESS[role]


def _visibility(access_level: str, visibility: str | None) -> str:
    if visibility:
        return visibility
    return "general" if access_level == "public" else "restricted"


def _is_general(access_level: str, visibility: str | None) -> bool:
    return access_level == "public" or _visibility(access_level, visibility) == "general"


def document_is_authorized(
    user: CurrentUser,
    access_level: str,
    department: str,
    *,
    visibility: str | None = None,
    semester: int | None = None,
    course_id: int | None = None,
    uploader_id: int | None = None,
) -> bool:
    """Return True if the caller may see a document with this metadata."""
    if user.role == "admin":
        return True
    if _is_general(access_level, visibility):
        if user.role == "student" and access_level in {"faculty", "admin"}:
            return False
        if user.role == "faculty" and access_level == "admin":
            return False
        return True
    if user.role == "faculty":
        if access_level not in allowed_access_levels("faculty"):
            return False
        if uploader_id is not None and uploader_id == user.user_id:
            return True
        if course_id is not None and course_id in user.taught_course_ids:
            return True
        return False
    if access_level not in allowed_access_levels("student"):
        return False
    if department != user.department_code:
        return False
    if semester is None or semester != user.current_semester:
        return False
    if course_id is not None and course_id not in user.enrolled_course_ids:
        return False
    return True


def sql_row_authorized(user: CurrentUser, row: dict[str, Any]) -> bool:
    """Return True when a SQL row is visible to the verified caller identity."""
    if user.role == "admin":
        return True
    student_id = row.get("student_id")
    if student_id is not None and user.role == "student" and int(student_id) != user.user_id:
        return False
    user_id = row.get("user_id")
    if user_id is not None and user.role == "student" and int(user_id) != user.user_id:
        return False
    if (
        user.role == "student"
        and "email" in row
        and row.get("id") is not None
        and int(row["id"]) != user.user_id
    ):
        return False
    if "access_level" in row and "department" in row:
        return document_payload_authorized(user, row)
    return True


def document_payload_authorized(user: CurrentUser, payload: dict[str, Any]) -> bool:
    course_id = payload.get("course_id")
    uploader_id = payload.get("uploader_id")
    semester = payload.get("semester")
    return document_is_authorized(
        user,
        str(payload.get("access_level", "public")),
        str(payload.get("department", "")),
        visibility=payload.get("visibility"),
        semester=int(semester) if semester is not None else None,
        course_id=int(course_id) if course_id is not None else None,
        uploader_id=int(uploader_id) if uploader_id is not None else None,
    )


def build_qdrant_filter(user: CurrentUser) -> qmodels.Filter | None:
    """Build a mandatory Qdrant filter from token identity and DB authorization state."""
    if user.role == "admin":
        return None

    general_clause = qmodels.Filter(
        should=[
            qmodels.FieldCondition(
                key="visibility",
                match=qmodels.MatchValue(value="general"),
            ),
            qmodels.FieldCondition(
                key="access_level",
                match=qmodels.MatchValue(value="public"),
            ),
        ]
    )
    if user.role == "faculty":
        faculty_should: list[qmodels.Condition] = [general_clause]
        if user.taught_course_ids:
            faculty_should.append(
                qmodels.FieldCondition(
                    key="course_id",
                    match=qmodels.MatchAny(any=list(user.taught_course_ids)),
                )
            )
        faculty_should.append(
            qmodels.FieldCondition(
                key="uploader_id",
                match=qmodels.MatchValue(value=user.user_id),
            )
        )
        return qmodels.Filter(
            must=[
                qmodels.Filter(should=faculty_should),
                qmodels.FieldCondition(
                    key="access_level",
                    match=qmodels.MatchAny(any=list(allowed_access_levels("faculty"))),
                ),
            ]
        )

    course_clause: list[qmodels.Condition] = [
        qmodels.IsNullCondition(is_null=qmodels.PayloadField(key="course_id")),
    ]
    if user.enrolled_course_ids:
        course_clause.append(
            qmodels.FieldCondition(
                key="course_id",
                match=qmodels.MatchAny(any=list(user.enrolled_course_ids)),
            )
        )
    restricted_clause = qmodels.Filter(
        must=[
            qmodels.FieldCondition(
                key="visibility",
                match=qmodels.MatchValue(value="restricted"),
            ),
            qmodels.FieldCondition(
                key="access_level",
                match=qmodels.MatchValue(value="student"),
            ),
            qmodels.FieldCondition(
                key="department",
                match=qmodels.MatchValue(value=user.department_code),
            ),
            qmodels.FieldCondition(
                key="semester",
                match=qmodels.MatchValue(value=user.current_semester),
            ),
            qmodels.Filter(should=course_clause),
        ]
    )
    return qmodels.Filter(should=[general_clause, restricted_clause])
