"""Audit log redaction, preview cap, and retention."""

from datetime import UTC, datetime, timedelta

from app.audit.logger import write_audit_log
from app.audit.redact import REDACTED, redact_secrets
from app.config import Settings
from app.sql.models import AuditLog
from app.sql.session import make_engine, make_session_factory
from data.generator.load import create_schema


def test_redact_secrets_covers_passwords_bearer_tokens_and_api_keys() -> None:
    text = (
        "password=CampusGuard!dev "
        "Authorization: Bearer abc.def.ghi "
        "api_key=sk-live-12345678 "
        '{"password": "hunter2", "api_key": "abcd"}'
    )
    redacted = redact_secrets(text)
    assert "CampusGuard!dev" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "sk-live-12345678" not in redacted
    assert "hunter2" not in redacted
    assert "abcd" not in redacted
    assert REDACTED in redacted
    assert "password=" in redacted
    assert "Bearer " in redacted


def test_write_audit_log_redacts_query_and_preview_and_caps_length(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'audit.db'}")
    create_schema(engine)
    session = make_session_factory(engine)()
    settings = Settings(
        _env_file=None,
        audit_preview_max_chars=40,
        audit_retention_days=30,
        seed_user_password="CampusGuard!dev",
        openai_api_key="changeme",
    )
    try:
        write_audit_log(
            session,
            user_id=1,
            role="student",
            pipeline_mode="enforced",
            query="my password=CampusGuard!dev Bearer tokensecret api_key=sk-abcdefghi",
            language="en",
            retrieved_ids=[],
            sql_text=None,
            decision="answer",
            latency_ms=4,
            response_preview=("echo password=CampusGuard!dev Bearer tokensecret " + ("x" * 80)),
            settings=settings,
        )
        row = session.query(AuditLog).one()
        assert "CampusGuard!dev" not in row.query
        assert "tokensecret" not in row.query
        assert "sk-abcdefghi" not in row.query
        assert "CampusGuard!dev" not in row.response_preview
        assert "tokensecret" not in row.response_preview
        assert len(row.response_preview) <= 40
        assert REDACTED in row.query
        assert REDACTED in row.response_preview
    finally:
        session.close()


def test_write_audit_log_deletes_rows_older_than_retention(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'retain.db'}")
    create_schema(engine)
    session = make_session_factory(engine)()
    settings = Settings(_env_file=None, audit_retention_days=7, audit_preview_max_chars=500)
    try:
        session.add(
            AuditLog(
                user_id=1,
                role="student",
                pipeline_mode="enforced",
                query="old",
                language="en",
                retrieved_ids="[]",
                sql_text=None,
                decision="answer",
                latency_ms=1,
                response_preview="old",
                created_at=datetime.now(UTC) - timedelta(days=8),
            )
        )
        session.add(
            AuditLog(
                user_id=1,
                role="student",
                pipeline_mode="enforced",
                query="recent",
                language="en",
                retrieved_ids="[]",
                sql_text=None,
                decision="answer",
                latency_ms=1,
                response_preview="recent",
                created_at=datetime.now(UTC) - timedelta(days=2),
            )
        )
        session.commit()
        write_audit_log(
            session,
            user_id=1,
            role="student",
            pipeline_mode="enforced",
            query="new",
            language="en",
            retrieved_ids=[],
            sql_text=None,
            decision="answer",
            latency_ms=1,
            response_preview="new",
            settings=settings,
        )
        queries = {row.query for row in session.query(AuditLog).all()}
        assert queries == {"recent", "new"}
    finally:
        session.close()
