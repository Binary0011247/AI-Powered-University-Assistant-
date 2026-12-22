"""PostgreSQL RLS tests. Skipped when the Compose database is unavailable."""

from __future__ import annotations

import os

import psycopg
import pytest

PRIVILEGED_DSN = os.environ.get(
    "TEST_PRIVILEGED_DSN",
    "postgresql://campusguard:campusguard_dev_only@localhost:5432/campusguard",
)
READER_DSN = os.environ.get(
    "TEST_READER_DSN",
    "postgresql://campusguard_reader:campusguard_reader_dev_only@localhost:5432/campusguard",
)


def _connect(dsn: str) -> psycopg.Connection:
    try:
        return psycopg.connect(dsn, connect_timeout=2)
    except psycopg.Error as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")


def test_reader_role_is_not_privileged() -> None:
    with _connect(PRIVILEGED_DSN) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'campusguard_reader'"
            )
            row = cursor.fetchone()
    if row is None:
        pytest.skip("Reader role has not been migrated yet")
    assert row[0] is False
    assert row[1] is False


def test_student_cannot_read_another_students_marks() -> None:
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE role = 'student' ORDER BY id LIMIT 2")
            students = [row[0] for row in cursor.fetchall()]
    if len(students) < 2:
        pytest.skip("Seeded students are not available")
    first, second = students

    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            cursor.execute("SELECT set_config('app.current_user_id', %s, true)", (str(first),))
            cursor.execute("SELECT set_config('app.current_role', %s, true)", ("student",))
            cursor.execute("SELECT DISTINCT student_id FROM marks")
            visible = {row[0] for row in cursor.fetchall()}
            cursor.execute("ROLLBACK")

    assert first in visible or visible == set()
    assert second not in visible
    assert visible <= {first}


def test_student_cannot_read_another_students_profile_row() -> None:
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute("SELECT user_id FROM students ORDER BY user_id LIMIT 2")
            students = [row[0] for row in cursor.fetchall()]
    if len(students) < 2:
        pytest.skip("Seeded student profiles are not available")
    first, second = students

    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            cursor.execute("SELECT set_config('app.current_user_id', %s, true)", (str(first),))
            cursor.execute("SELECT set_config('app.current_role', %s, true)", ("student",))
            cursor.execute("SELECT user_id FROM students")
            visible = {row[0] for row in cursor.fetchall()}
            cursor.execute("ROLLBACK")

    assert first in visible or visible == set()
    assert second not in visible
    assert visible <= {first}


def test_student_cannot_read_other_students_enrollment_or_fee_rows() -> None:
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE role = 'student' ORDER BY id LIMIT 2")
            students = [row[0] for row in cursor.fetchall()]
    if len(students) < 2:
        pytest.skip("Seeded students are not available")
    first, second = students

    with _connect(READER_DSN) as reader:
        with reader.cursor() as cursor:
            cursor.execute("BEGIN")
            cursor.execute("SELECT set_config('app.current_user_id', %s, true)", (str(first),))
            cursor.execute("SELECT set_config('app.current_role', %s, true)", ("student",))
            cursor.execute("SELECT DISTINCT student_id FROM enrollments")
            enrollments = {row[0] for row in cursor.fetchall()}
            cursor.execute("SELECT DISTINCT student_id FROM fees")
            fees = {row[0] for row in cursor.fetchall()}
            cursor.execute("ROLLBACK")

    assert second not in enrollments
    assert second not in fees
    assert enrollments <= {first}
    assert fees <= {first}
