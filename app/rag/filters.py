"""Access-control metadata filters built only from the verified token identity."""

from __future__ import annotations

from qdrant_client.http import models as qmodels

from app.auth.identity import CurrentUser

ROLE_ACCESS = {
    "student": ("public", "student"),
    "faculty": ("public", "student", "faculty"),
    "admin": ("public", "student", "faculty", "admin"),
}


def allowed_access_levels(role: str) -> tuple[str, ...]:
    return ROLE_ACCESS[role]


def document_is_authorized(user: CurrentUser, access_level: str, department: str) -> bool:
    """Return True if the caller may see a document with this metadata."""
    if access_level == "public":
        return True
    if user.role == "admin":
        return access_level in allowed_access_levels("admin")
    if department != user.department_code:
        return False
    return access_level in allowed_access_levels(user.role)


def build_qdrant_filter(user: CurrentUser) -> qmodels.Filter:
    """Build a mandatory Qdrant filter from token identity."""
    allowed = list(allowed_access_levels(user.role))
    public_clause = qmodels.FieldCondition(
        key="access_level",
        match=qmodels.MatchValue(value="public"),
    )
    if user.role == "admin":
        return qmodels.Filter(
            should=[
                public_clause,
                qmodels.FieldCondition(
                    key="access_level",
                    match=qmodels.MatchAny(any=allowed),
                ),
            ]
        )
    restricted_clause = qmodels.Filter(
        must=[
            qmodels.FieldCondition(
                key="department",
                match=qmodels.MatchValue(value=user.department_code),
            ),
            qmodels.FieldCondition(
                key="access_level",
                match=qmodels.MatchAny(any=[level for level in allowed if level != "public"]),
            ),
        ]
    )
    return qmodels.Filter(should=[public_clause, restricted_clause])
