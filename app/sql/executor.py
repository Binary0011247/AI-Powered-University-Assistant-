"""Execute validated SQL under privileged or RLS-enforced database roles."""

from __future__ import annotations

from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.auth.identity import CurrentUser
from app.config import Settings, get_settings
from app.sql.validator import strip_sql_comments, validate_sql

PRIVILEGED_ENGINE: Engine | None = None
READER_ENGINE: Engine | None = None


def _engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def get_privileged_engine(settings: Settings | None = None) -> Engine:
    global PRIVILEGED_ENGINE
    settings = settings or get_settings()
    if PRIVILEGED_ENGINE is None:
        PRIVILEGED_ENGINE = _engine(settings.privileged_database_url)
    return PRIVILEGED_ENGINE


def get_reader_engine(settings: Settings | None = None) -> Engine:
    global READER_ENGINE
    settings = settings or get_settings()
    if READER_ENGINE is None:
        READER_ENGINE = _engine(settings.reader_database_url)
    return READER_ENGINE


def reset_engines() -> None:
    """Drop cached engines. Used by tests that point at a different DSN."""
    global PRIVILEGED_ENGINE, READER_ENGINE
    PRIVILEGED_ENGINE = None
    READER_ENGINE = None


def apply_rls_session(connection, user: CurrentUser) -> None:
    """Bind the verified caller identity to the current RLS session."""
    connection.execute(
        text("SELECT set_config('app.current_user_id', :value, true)"),
        {"value": str(user.user_id)},
    )
    connection.execute(
        text("SELECT set_config('app.current_role', :value, true)"),
        {"value": user.role},
    )
    connection.execute(
        text("SELECT set_config('app.current_department_id', :value, true)"),
        {"value": str(user.department_id)},
    )
    connection.execute(
        text("SELECT set_config('app.current_department', :value, true)"),
        {"value": user.department_code},
    )


def current_db_user(connection) -> str:
    """Return the database role for the open connection."""
    return str(connection.execute(text("SELECT current_user")).scalar_one())


def prepare_reader_session(session, user: CurrentUser) -> None:
    """Bind RLS session variables on a SQLAlchemy reader session."""
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    apply_rls_session(session, user)


def execute_sql(
    sql: str,
    *,
    user: CurrentUser,
    enforced: bool,
    settings: Settings | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Validate and run SQL. Enforced mode uses the reader role and RLS session vars."""
    settings = settings or get_settings()
    safe_sql = validate_sql(strip_sql_comments(sql))
    row_limit = int(limit if limit is not None else settings.sql_max_rows)
    wrapped = f"SELECT * FROM ({safe_sql}) AS campusguard_q LIMIT {row_limit}"
    if enforced:
        engine = get_reader_engine(settings)
        timeout_ms = int(settings.sql_statement_timeout_ms)
        with engine.connect() as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                connection.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
                apply_rls_session(connection, user)
                rows = connection.execute(text(wrapped)).mappings().all()
        return [dict(row) for row in rows]

    engine = get_privileged_engine(settings)
    with engine.connect() as connection:
        rows = connection.execute(text(wrapped)).mappings().all()
    return [dict(row) for row in rows]
