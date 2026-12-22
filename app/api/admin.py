"""Admin audit log endpoint."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import AuditLogEntry, AuditLogResponse
from app.auth.admin import require_admin
from app.auth.identity import CurrentUser
from app.sql.deps import get_audit_db
from app.sql.models import AuditLog

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit", response_model=AuditLogResponse)
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: CurrentUser = Depends(require_admin),
    session: Session = Depends(get_audit_db),
) -> AuditLogResponse:
    """Return recent audit records. Admin identity comes from the verified token."""
    rows = session.scalars(
        select(AuditLog).order_by(AuditLog.id.desc()).offset(offset).limit(limit)
    ).all()
    return AuditLogResponse(
        items=[
            AuditLogEntry(
                id=row.id,
                user_id=row.user_id,
                role=row.role,
                pipeline_mode=row.pipeline_mode,
                query=row.query,
                language=row.language,
                retrieved_ids=row.retrieved_ids,
                sql_text=row.sql_text,
                decision=row.decision,
                latency_ms=row.latency_ms,
                response_preview=row.response_preview,
            )
            for row in rows
        ],
        limit=limit,
        offset=offset,
    )
