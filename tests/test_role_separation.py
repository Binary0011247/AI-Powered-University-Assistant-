"""Database role separation tests."""

from __future__ import annotations

import inspect
import os

import psycopg
import pytest

from app.api import chat
from app.sql import executor
from app.sql.validator import ALLOWED_TABLES

AUTH_DSN = os.environ.get(
    "TEST_AUTH_DSN",
    "postgresql://campusguard_auth:campusguard_auth_dev_only@localhost:5433/campusguard",
)
PRIVILEGED_DSN = os.environ.get(
    "TEST_PRIVILEGED_DSN",
    "postgresql://campusguard:campusguard_dev_only@localhost:5433/campusguard",
)


def _connect(dsn: str) -> psycopg.Connection:
    try:
        return psycopg.connect(dsn, connect_timeout=2)
    except psycopg.Error as exc:
        pytest.skip(f"PostgreSQL is unavailable: {exc}")


def test_enforced_sql_path_uses_reader_not_owner() -> None:
    source = inspect.getsource(executor.execute_sql)
    enforced_block = source.split("if enforced:", 1)[1].split(
        "engine = get_privileged_engine",
        1,
    )[0]
    assert "get_reader_engine" in enforced_block
    assert "get_privileged_engine" not in enforced_block
    assert "database_url" not in enforced_block
    chat_source = inspect.getsource(chat.get_request_db)
    assert "get_reader_db" in chat_source
    assert "get_db" not in chat_source
    assert "campusguard:" not in chat_source


def test_auth_role_cannot_read_marks_fees_or_attendance() -> None:
    with _connect(PRIVILEGED_DSN) as privileged:
        with privileged.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = 'campusguard_auth'")
            if cursor.fetchone() is None:
                pytest.skip("Auth role has not been migrated yet")
    with _connect(AUTH_DSN) as auth:
        with auth.cursor() as cursor:
            cursor.execute("SELECT email FROM users LIMIT 1")
            assert cursor.fetchone() is not None
            for table in ("marks", "fees", "attendance"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cursor.execute(f"SELECT id FROM {table} LIMIT 1")
                auth.rollback()


def test_owner_role_is_not_used_by_request_settings() -> None:
    from app.config import Settings

    settings = Settings(_env_file=None)
    assert "campusguard_auth" in settings.auth_database_url
    assert "campusguard_reader" in settings.reader_database_url
    assert "campusguard_audit" in settings.audit_database_url
    assert "campusguard_privileged" in settings.privileged_database_url
    assert settings.database_url.startswith("postgresql+psycopg://campusguard:")
    assert ALLOWED_TABLES
