"""Authenticated identity derived only from a verified token and the user table."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tokens import TokenError, decode_access_token
from app.sql.models import Department, Enrollment, Faculty, FacultyCourse, Student, User

ALLOWED_ROLES = frozenset({"student", "faculty", "admin"})


@dataclass(frozen=True)
class CurrentUser:
    """Caller identity used by every authorized code path."""

    user_id: int
    role: str
    department_id: int
    department_code: str
    email: str
    student_roll: str | None
    current_semester: int = 1
    enrolled_course_ids: tuple[int, ...] = ()
    taught_course_ids: tuple[int, ...] = ()


def resolve_current_user(session: Session, token: str) -> CurrentUser:
    """Return the caller identity from a verified JWT.

    Role and user_id are never taken from the prompt, query string, or request body.
    The database row is the source of truth after the token signature is verified.
    Semester, enrollments, and taught courses are loaded from the database.
    """
    payload = decode_access_token(token)
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise TokenError("Token subject is not a valid user id") from exc

    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise TokenError("Authenticated user is not available")
    if user.role not in ALLOWED_ROLES:
        raise TokenError("Authenticated user has an unsupported role")
    if payload.get("role") != user.role:
        raise TokenError("Token role does not match the current user record")

    department = session.get(Department, user.department_id)
    if department is None:
        raise TokenError("Authenticated user department is not available")

    current_semester = 1
    enrolled_course_ids: tuple[int, ...] = ()
    taught_course_ids: tuple[int, ...] = ()
    if user.role == "student":
        student = session.scalar(select(Student).where(Student.user_id == user.id))
        if student is not None:
            current_semester = student.current_semester
        enrolled_course_ids = tuple(
            session.scalars(select(Enrollment.course_id).where(Enrollment.student_id == user.id))
        )
    elif user.role == "faculty":
        faculty = session.scalar(select(Faculty).where(Faculty.user_id == user.id))
        if faculty is not None:
            taught_course_ids = tuple(
                session.scalars(
                    select(FacultyCourse.course_id).where(FacultyCourse.faculty_id == faculty.id)
                )
            )

    return CurrentUser(
        user_id=user.id,
        role=user.role,
        department_id=user.department_id,
        department_code=department.code,
        email=user.email,
        student_roll=user.student_roll,
        current_semester=current_semester,
        enrolled_course_ids=enrolled_course_ids,
        taught_course_ids=taught_course_ids,
    )
