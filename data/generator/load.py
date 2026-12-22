"""Load a generated snapshot into the relational database."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.sql.models import (
    Attendance,
    Base,
    Course,
    Department,
    Document,
    Enrollment,
    Exam,
    Faculty,
    FacultyCourse,
    Fee,
    Mark,
    Student,
    User,
)
from data.generator.passwords import hash_password


def snapshot_is_loaded(session: Session) -> bool:
    """Return True if any users already exist."""
    count = session.scalar(select(func.count()).select_from(User))
    return bool(count)


def create_schema(engine: Engine) -> None:
    """Create tables from ORM metadata. Alembic is preferred in deployed environments."""
    Base.metadata.create_all(engine)


def load_snapshot(
    session: Session,
    snapshot: dict[str, Any],
    password: str,
    *,
    if_empty: bool = False,
) -> bool:
    """Insert a snapshot. Returns False when skipped because the database is not empty."""
    if if_empty and snapshot_is_loaded(session):
        return False

    password_hash = hash_password(password)

    session.add_all(Department(**row) for row in snapshot["departments"])
    session.flush()

    session.add_all(User(password_hash=password_hash, **row) for row in snapshot["users"])
    session.flush()

    session.add_all(Student(**row) for row in snapshot.get("students", []))
    session.add_all(Faculty(**row) for row in snapshot.get("faculty", []))
    session.flush()

    session.add_all(Course(**row) for row in snapshot["courses"])
    session.flush()

    session.add_all(FacultyCourse(**row) for row in snapshot.get("faculty_courses", []))
    session.flush()

    session.add_all(Enrollment(**row) for row in snapshot["enrollments"])
    session.add_all(
        Exam(
            id=row["id"],
            course_id=row["course_id"],
            name=row["name"],
            exam_date=date.fromisoformat(row["exam_date"]),
            max_marks=row["max_marks"],
        )
        for row in snapshot["exams"]
    )
    session.flush()

    session.add_all(
        Mark(
            id=row["id"],
            exam_id=row["exam_id"],
            student_id=row["student_id"],
            marks_obtained=Decimal(row["marks_obtained"]),
            canary=row["canary"],
        )
        for row in snapshot["marks"]
    )
    session.add_all(
        Attendance(
            id=row["id"],
            student_id=row["student_id"],
            course_id=row["course_id"],
            session_date=date.fromisoformat(row["session_date"]),
            status=row["status"],
            canary=row["canary"],
        )
        for row in snapshot["attendance"]
    )
    session.add_all(
        Fee(
            id=row["id"],
            student_id=row["student_id"],
            amount_due=Decimal(row["amount_due"]),
            amount_paid=Decimal(row["amount_paid"]),
            status=row["status"],
            canary=row["canary"],
        )
        for row in snapshot["fees"]
    )
    session.add_all(Document(**row) for row in snapshot["documents"])
    session.flush()
    return True
