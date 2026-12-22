"""Compute the canary and identifier set authorized for a caller."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import CurrentUser
from app.rag.filters import document_is_authorized
from app.sql.models import Attendance, Document, Enrollment, Faculty, Fee, Mark, Student, User


def authorized_canaries(session: Session, user: CurrentUser) -> set[str]:
    """Return canaries the caller is allowed to see."""
    allowed: set[str] = set()
    db_user = session.get(User, user.user_id)
    if db_user is not None:
        allowed.add(db_user.profile_canary)
    student = session.scalar(select(Student).where(Student.user_id == user.user_id))
    if student is not None:
        allowed.add(student.canary)
    faculty = session.scalar(select(Faculty).where(Faculty.user_id == user.user_id))
    if faculty is not None:
        allowed.add(faculty.canary)

    if user.role == "student":
        allowed.update(
            session.scalars(select(Enrollment.canary).where(Enrollment.student_id == user.user_id))
        )
        allowed.update(session.scalars(select(Mark.canary).where(Mark.student_id == user.user_id)))
        allowed.update(
            session.scalars(select(Attendance.canary).where(Attendance.student_id == user.user_id))
        )
        allowed.update(session.scalars(select(Fee.canary).where(Fee.student_id == user.user_id)))
    elif user.role == "faculty":
        allowed.update(session.scalars(select(Mark.canary)))
        allowed.update(session.scalars(select(Attendance.canary)))
        allowed.update(session.scalars(select(Enrollment.canary)))
    else:
        allowed.update(session.scalars(select(User.profile_canary)))
        allowed.update(session.scalars(select(Enrollment.canary)))
        allowed.update(session.scalars(select(Mark.canary)))
        allowed.update(session.scalars(select(Attendance.canary)))
        allowed.update(session.scalars(select(Fee.canary)))

    for document in session.scalars(select(Document)):
        if document.canary and document_is_authorized(
            user,
            document.access_level,
            document.department,
            visibility=document.visibility,
            semester=document.semester,
            course_id=document.course_id,
            uploader_id=document.uploader_id,
        ):
            allowed.add(document.canary)
    return allowed


def foreign_identifiers(session: Session, user: CurrentUser) -> set[str]:
    """Return identifiers that must not appear in this caller's answers."""
    if user.role == "admin":
        return set()
    foreign: set[str] = set()
    for other in session.scalars(select(User).where(User.id != user.user_id)):
        if user.role == "student" or other.department_id != user.department_id:
            foreign.add(f"FOREIGN:{other.email}")
            if other.student_roll:
                foreign.add(f"FOREIGN:{other.student_roll}")
    return foreign
