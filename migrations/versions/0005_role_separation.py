"""Separate auth, reader, audit, and privileged database roles.

Revision ID: 0005_role_separation
Revises: 0004_force_rls
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

from app.config import get_settings

revision: str = "0005_role_separation"
down_revision: str | None = "0004_force_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AUTH_ROLE = "campusguard_auth"
AUDIT_ROLE = "campusguard_audit"
PRIVILEGED_ROLE = "campusguard_privileged"
IDENTITY_TABLES = (
    "users",
    "students",
    "departments",
    "enrollments",
    "faculty",
    "faculty_courses",
)


def _create_role(name: str, password: str, *, bypassrls: bool) -> None:
    bypass = "BYPASSRLS" if bypassrls else "NOBYPASSRLS"
    escaped = password.replace("'", "''")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{name}') THEN
                CREATE ROLE {name} LOGIN PASSWORD '{escaped}'
                    NOSUPERUSER {bypass} INHERIT NOCREATEDB NOCREATEROLE;
            END IF;
        END
        $$;
        """
    )


def upgrade() -> None:
    settings = get_settings()
    database = settings.postgres_db.replace("'", "''")
    _create_role(AUTH_ROLE, settings.auth_db_password, bypassrls=False)
    _create_role(AUDIT_ROLE, settings.audit_db_password, bypassrls=False)
    _create_role(PRIVILEGED_ROLE, settings.privileged_db_password, bypassrls=True)

    for role in (AUTH_ROLE, AUDIT_ROLE, PRIVILEGED_ROLE):
        op.execute(f"GRANT CONNECT ON DATABASE {database} TO {role}")
        op.execute(f"GRANT USAGE ON SCHEMA public TO {role}")

    op.execute(
        f"GRANT SELECT (id, email, password_hash, full_name, full_name_hi, role, "
        f"department_id, student_roll, is_active, profile_canary) ON users TO {AUTH_ROLE}"
    )
    op.execute(
        f"GRANT SELECT (id, user_id, roll_no, department, current_semester, canary) "
        f"ON students TO {AUTH_ROLE}"
    )
    op.execute(f"GRANT SELECT (id, code, name, name_hi) ON departments TO {AUTH_ROLE}")
    op.execute(f"GRANT SELECT (id, student_id, course_id) ON enrollments TO {AUTH_ROLE}")
    op.execute(f"GRANT SELECT (id, user_id, department) ON faculty TO {AUTH_ROLE}")
    op.execute(f"GRANT SELECT (id, faculty_id, course_id) ON faculty_courses TO {AUTH_ROLE}")

    for table in IDENTITY_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_auth ON {table}")
        op.execute(
            f"""
            CREATE POLICY {table}_auth ON {table} FOR SELECT TO {AUTH_ROLE}
            USING (true)
            """
        )

    op.execute(f"GRANT SELECT, INSERT ON audit_logs TO {AUDIT_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE audit_logs_id_seq TO {AUDIT_ROLE}")
    op.execute(f"DROP POLICY IF EXISTS audit_logs_audit ON audit_logs")
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY audit_logs_audit ON audit_logs FOR ALL TO {AUDIT_ROLE}
        USING (true)
        WITH CHECK (true)
        """
    )

    op.execute(
        f"GRANT SELECT ON departments, users, courses, enrollments, exams, marks, "
        f"attendance, fees, documents, students, faculty, faculty_courses TO {PRIVILEGED_ROLE}"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS audit_logs_audit ON audit_logs")
    op.execute("ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY")
    for table in IDENTITY_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_auth ON {table}")
