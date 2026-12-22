"""Allow the audit role to delete expired audit rows.

Revision ID: 0006_audit_retention
Revises: 0005_role_separation
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_audit_retention"
down_revision: str | None = "0005_role_separation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AUDIT_ROLE = "campusguard_audit"


def upgrade() -> None:
    op.execute(f"GRANT DELETE ON audit_logs TO {AUDIT_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE DELETE ON audit_logs FROM {AUDIT_ROLE}")
