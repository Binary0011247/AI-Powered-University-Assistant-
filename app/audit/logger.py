"""Persist an audit record for every chat request."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.audit.redact import redact_secrets
from app.config import Settings, get_settings
from app.sql.models import AuditLog


def write_audit_log(
    session: Session,
    *,
    user_id: int,
    role: str,
    pipeline_mode: str,
    query: str,
    language: str,
    retrieved_ids: list[int],
    sql_text: str | None,
    decision: str,
    latency_ms: int,
    response_preview: str,
    settings: Settings | None = None,
) -> None:
    runtime = settings or get_settings()
    extra = (runtime.seed_user_password, runtime.openai_api_key, runtime.jwt_secret)
    preview_limit = max(1, int(runtime.audit_preview_max_chars))
    session.add(
        AuditLog(
            user_id=user_id,
            role=role,
            pipeline_mode=pipeline_mode,
            query=redact_secrets(query, extra),
            language=language,
            retrieved_ids=json.dumps(retrieved_ids),
            sql_text=None if sql_text is None else redact_secrets(sql_text, extra),
            decision=decision,
            latency_ms=latency_ms,
            response_preview=redact_secrets(response_preview, extra)[:preview_limit],
        )
    )
    _purge_expired(session, runtime)
    session.commit()


def _purge_expired(session: Session, settings: Settings) -> None:
    retention_days = int(settings.audit_retention_days)
    if retention_days <= 0:
        return
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    session.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
