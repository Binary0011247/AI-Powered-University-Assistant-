"""RLS policies, reader role, and audit log.

Revision ID: 0002_rls_audit
Revises: 0001_initial_schema
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.config import get_settings

revision: str = "0002_rls_audit"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

READER_ROLE = "campusguard_reader"


def upgrade() -> None:
    settings = get_settings()
    password = settings.reader_db_password.replace("'", "''")
    database = settings.postgres_db.replace("'", "''")

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("pipeline_mode", sa.String(length=16), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("retrieved_ids", sa.Text(), nullable=False),
        sa.Column("sql_text", sa.Text(), nullable=True),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("response_preview", sa.Text(), nullable=False),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])

    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{READER_ROLE}') THEN
                CREATE ROLE {READER_ROLE} LOGIN PASSWORD '{password}'
                    NOSUPERUSER NOBYPASSRLS INHERIT NOCREATEDB NOCREATEROLE;
            END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT CONNECT ON DATABASE {database} TO {READER_ROLE}")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {READER_ROLE}")
    op.execute(
        f"GRANT SELECT ON departments, courses, enrollments, exams, marks, "
        f"attendance, fees, documents TO {READER_ROLE}"
    )
    op.execute(
        f"GRANT SELECT (id, email, full_name, full_name_hi, role, department_id, "
        f"student_roll, is_active, profile_canary) ON users TO {READER_ROLE}"
    )

    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE enrollments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE marks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE attendance ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fees ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")

    op.execute(
        f"""
        CREATE POLICY users_reader ON users FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR id = NULLIF(current_setting('app.current_user_id', true), '')::int
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND department_id = NULLIF(
                    current_setting('app.current_department_id', true), ''
                )::int
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY enrollments_reader ON enrollments FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR student_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND course_id IN (
                    SELECT id FROM courses
                    WHERE faculty_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::int
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY marks_reader ON marks FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR student_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND exam_id IN (
                    SELECT e.id FROM exams e
                    JOIN courses c ON c.id = e.course_id
                    WHERE c.faculty_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::int
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY attendance_reader ON attendance FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR student_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND course_id IN (
                    SELECT id FROM courses
                    WHERE faculty_id = NULLIF(
                        current_setting('app.current_user_id', true), ''
                    )::int
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY fees_reader ON fees FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR student_id = NULLIF(current_setting('app.current_user_id', true), '')::int
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY documents_reader ON documents FOR SELECT TO {READER_ROLE}
        USING (
            access_level = 'public'
            OR current_setting('app.current_role', true) = 'admin'
            OR (
                department = current_setting('app.current_department', true)
                AND (
                    (
                        current_setting('app.current_role', true) = 'student'
                        AND access_level IN ('public', 'student')
                    )
                    OR (
                        current_setting('app.current_role', true) = 'faculty'
                        AND access_level IN ('public', 'student', 'faculty')
                    )
                )
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS documents_reader ON documents")
    op.execute("DROP POLICY IF EXISTS fees_reader ON fees")
    op.execute("DROP POLICY IF EXISTS attendance_reader ON attendance")
    op.execute("DROP POLICY IF EXISTS marks_reader ON marks")
    op.execute("DROP POLICY IF EXISTS enrollments_reader ON enrollments")
    op.execute("DROP POLICY IF EXISTS users_reader ON users")
    op.execute("ALTER TABLE documents DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fees DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE attendance DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE marks DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE enrollments DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")
