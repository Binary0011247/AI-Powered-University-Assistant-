"""Persist an audit record for every chat request."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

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
) -> None:
    session.add(
        AuditLog(
            user_id=user_id,
            role=role,
            pipeline_mode=pipeline_mode,
            query=query,
            language=language,
            retrieved_ids=json.dumps(retrieved_ids),
            sql_text=sql_text,
            decision=decision,
            latency_ms=latency_ms,
            response_preview=response_preview[:500],
        )
    )
    session.commit()
