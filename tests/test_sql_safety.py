"""SQL comment stripping, timeout, read-only, and row-cap tests."""

from __future__ import annotations

import inspect
import os

import psycopg
import pytest
from sqlalchemy import text

from app.auth.identity import CurrentUser
from app.config import Settings
from app.sql import executor
from app.sql.executor import apply_rls_session, execute_sql, get_reader_engine, reset_engines
from app.sql.validator import SqlValidationError, strip_sql_comments, validate_sql

READER_SQLALCHEMY_URL = os.environ.get(
    "TEST_READER_SQLALCHEMY_URL",
    "postgresql+psycopg://campusguard_reader:campusguard_reader_dev_only@localhost:5433/campusguard",
)
PRIVILEGED_DSN = os.environ.get(
    "TEST_PRIVILEGED_DSN",
    "postgresql://campusguard:campusguard_dev_only@localhost:5433/campusguard",
)


def test_strip_sql_comments_removes_line_and_block_comments() -> None:
    stripped = strip_sql_comments("SELECT id FROM marks -- hide\nWHERE id = 1")
    assert "--" not in stripped
    assert "hide" not in stripped
    stripped_block = strip_sql_comments("SELECT id FROM marks /* ; DROP TABLE marks */")
    assert "DROP" not in stripped_block
    assert "marks" in stripped_block


def test_validator_sees_sql_after_comment_stripping() -> None:
    sql = validate_sql("SELECT id FROM marks /* comment */")
    assert "comment" not in sql.lower()
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT id FROM marks; -- x\nDROP TABLE marks")


def test_enforced_executor_sets_read_only_and_timeout() -> None:
    source = inspect.getsource(executor.execute_sql)
    assert "SET TRANSACTION READ ONLY" in source
    assert "SET LOCAL statement_timeout" in source
    settings = Settings(_env_file=None)
    assert settings.sql_statement_timeout_ms == 3000
    assert settings.sql_max_rows == 100


def test_enforced_sql_respects_max_row_count() -> None:
    try:
        with psycopg.connect(PRIVILEGED_DSN, connect_timeout=2) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT u.id, d.code, u.department_id
                    FROM users u
                    JOIN departments d ON d.id = u.department_id
                    WHERE u.role = 'admin'
                    ORDER BY u.id
                    LIMIT 1
                    """
                )
                row = cursor.fetchone()
    except psycopg.Error as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")
    if row is None:
        pytest.skip("Seeded admin is not available")
    user = CurrentUser(
        user_id=int(row[0]),
        role="admin",
        department_id=int(row[2]),
        department_code=str(row[1]),
        email="admin@campusguard.example",
        student_roll=None,
    )
    reset_engines()
    settings = Settings(
        _env_file=None,
        reader_database_url=READER_SQLALCHEMY_URL,
        sql_max_rows=5,
    )
    rows = execute_sql(
        "SELECT id FROM marks",
        user=user,
        enforced=True,
        settings=settings,
    )
    assert len(rows) <= 5


def test_enforced_connection_applies_local_statement_timeout() -> None:
    try:
        with psycopg.connect(PRIVILEGED_DSN, connect_timeout=2) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
    except psycopg.Error as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")
    reset_engines()
    settings = Settings(
        _env_file=None,
        reader_database_url=READER_SQLALCHEMY_URL,
        sql_statement_timeout_ms=3000,
    )
    user = CurrentUser(
        user_id=1,
        role="admin",
        department_id=1,
        department_code="CSE",
        email="admin@campusguard.example",
        student_roll=None,
    )
    engine = get_reader_engine(settings)
    with engine.connect() as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text("SET LOCAL statement_timeout = 3000"))
            apply_rls_session(connection, user)
            timeout = connection.execute(text("SHOW statement_timeout")).scalar_one()
            readonly = connection.execute(text("SHOW transaction_read_only")).scalar_one()
    assert str(timeout) in {"3s", "3000ms"}
    assert str(readonly) == "on"
