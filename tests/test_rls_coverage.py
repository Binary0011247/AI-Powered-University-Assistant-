"""Table-by-table RLS coverage for every SQL allow-listed table."""

from __future__ import annotations

import os

import psycopg
import pytest
from sqlalchemy import text

from app.auth.identity import CurrentUser
from app.config import Settings
from app.sql.executor import (
    apply_rls_session,
    current_db_user,
    get_reader_engine,
    reset_engines,
)
from app.sql.validator import ALLOWED_TABLES

PRIVILEGED_DSN = os.environ.get(
    "TEST_PRIVILEGED_DSN",
    "postgresql://campusguard:campusguard_dev_only@localhost:5433/campusguard",
)
READER_DSN = os.environ.get(
    "TEST_READER_DSN",
    "postgresql://campusguard_reader:campusguard_reader_dev_only@localhost:5433/campusguard",
)
READER_SQLALCHEMY_URL = os.environ.get(
    "TEST_READER_SQLALCHEMY_URL",
    READER_DSN.replace("postgresql://", "postgresql+psycopg://", 1),
)


def _connect(dsn: str) -> psycopg.Connection:
    try:
        return psycopg.connect(dsn, connect_timeout=2)
    except psycopg.Error as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")


def _student_pair() -> tuple[int, int, str, int]:
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute(
                """
                SELECT u.id, d.code, u.department_id
                FROM users u
                JOIN departments d ON d.id = u.department_id
                WHERE u.role = 'student'
                ORDER BY u.id
                LIMIT 2
                """
            )
            rows = cursor.fetchall()
    if len(rows) < 2:
        pytest.skip("Seeded students are not available")
    first_id, department, department_id = rows[0]
    second_id = rows[1][0]
    return int(first_id), int(second_id), str(department), int(department_id)


def _set_student(cursor: psycopg.Cursor, user_id: int, department: str, department_id: int) -> None:
    cursor.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
    cursor.execute("SELECT set_config('app.current_role', %s, true)", ("student",))
    cursor.execute("SELECT set_config('app.current_department', %s, true)", (department,))
    cursor.execute(
        "SELECT set_config('app.current_department_id', %s, true)",
        (str(department_id),),
    )


def test_every_allow_listed_table_has_forced_rls_and_a_policy() -> None:
    with _connect(PRIVILEGED_DSN) as connection:
        with connection.cursor() as cursor:
            for table in sorted(ALLOWED_TABLES):
                cursor.execute(
                    """
                    SELECT c.relrowsecurity, c.relforcerowsecurity
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relname = %s
                    """,
                    (table,),
                )
                flags = cursor.fetchone()
                assert flags is not None, table
                assert flags[0] is True, f"{table} RLS is not enabled"
                assert flags[1] is True, f"{table} FORCE ROW LEVEL SECURITY is not enabled"
                cursor.execute(
                    """
                    SELECT polname
                    FROM pg_policy p
                    JOIN pg_class c ON c.oid = p.polrelid
                    WHERE c.relname = %s
                    """,
                    (table,),
                )
                policies = [row[0] for row in cursor.fetchall()]
                assert policies, f"{table} has no RLS policy"


@pytest.mark.parametrize(
    ("table", "owner_column"),
    [
        ("users", "id"),
        ("students", "user_id"),
        ("enrollments", "student_id"),
        ("marks", "student_id"),
        ("attendance", "student_id"),
        ("fees", "student_id"),
    ],
)
def test_student_cannot_read_another_students_rows(table: str, owner_column: str) -> None:
    first, second, department, department_id = _student_pair()
    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            _set_student(cursor, first, department, department_id)
            cursor.execute(f"SELECT DISTINCT {owner_column} FROM {table}")
            visible = {row[0] for row in cursor.fetchall()}
            cursor.execute("ROLLBACK")
    assert second not in visible
    assert visible <= {first}


def test_student_cannot_read_another_students_restricted_documents() -> None:
    first, second, department, department_id = _student_pair()
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute(
                """
                SELECT d.id
                FROM documents d
                JOIN students s ON s.department = d.department
                WHERE s.user_id = %s
                  AND d.visibility = 'restricted'
                  AND d.semester = s.current_semester
                LIMIT 1
                """,
                (second,),
            )
            foreign = cursor.fetchone()
    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            _set_student(cursor, first, department, department_id)
            cursor.execute("SELECT id FROM documents WHERE visibility = 'restricted'")
            visible = {row[0] for row in cursor.fetchall()}
            cursor.execute("ROLLBACK")
    if foreign is not None:
        with _connect(PRIVILEGED_DSN) as privileged:
            with privileged.cursor() as cursor:
                cursor.execute(
                    "SELECT department, semester FROM documents WHERE id = %s",
                    (foreign[0],),
                )
                foreign_meta = cursor.fetchone()
                cursor.execute(
                    "SELECT department, current_semester FROM students WHERE user_id = %s",
                    (first,),
                )
                own_meta = cursor.fetchone()
        if foreign_meta != own_meta:
            assert foreign[0] not in visible


def test_student_cannot_read_faculty_or_faculty_course_rows() -> None:
    first, _second, department, department_id = _student_pair()
    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            _set_student(cursor, first, department, department_id)
            cursor.execute("SELECT id FROM faculty")
            faculty_ids = cursor.fetchall()
            cursor.execute("SELECT id FROM faculty_courses")
            taught = cursor.fetchall()
            cursor.execute("ROLLBACK")
    assert faculty_ids == []
    assert taught == []


@pytest.mark.parametrize("table", sorted(ALLOWED_TABLES))
def test_reader_without_session_variables_returns_zero_rows(table: str) -> None:
    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
    assert count == 0


def test_enforced_request_path_connects_as_campusguard_reader() -> None:
    first, _second, department, department_id = _student_pair()
    settings = Settings(
        _env_file=None,
        reader_database_url=READER_SQLALCHEMY_URL,
    )
    user = CurrentUser(
        user_id=first,
        role="student",
        department_id=department_id,
        department_code=department,
        email="student@campusguard.example",
        student_roll=None,
    )
    reset_engines()
    engine = get_reader_engine(settings)
    with engine.connect() as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            apply_rls_session(connection, user)
            assert current_db_user(connection) == "campusguard_reader"
