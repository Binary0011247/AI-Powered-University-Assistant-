"""Students, faculty, course semester, and document visibility metadata.

Revision ID: 0003_semester_acl
Revises: 0002_rls_audit
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_semester_acl"
down_revision: str | None = "0002_rls_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

READER_ROLE = "campusguard_reader"


def upgrade() -> None:
    op.add_column(
        "courses",
        sa.Column("semester", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "documents",
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="restricted"),
    )
    op.add_column(
        "documents",
        sa.Column("semester", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("documents", sa.Column("uploader_id", sa.Integer(), nullable=True))
    op.add_column(
        "documents",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="published"),
    )
    op.add_column(
        "documents",
        sa.Column("content_hash", sa.String(length=64), nullable=False, server_default=""),
    )
    op.create_foreign_key(
        "fk_documents_uploader_id_users",
        "documents",
        "users",
        ["uploader_id"],
        ["id"],
    )

    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("roll_no", sa.String(length=32), nullable=False),
        sa.Column("department", sa.String(length=16), nullable=False),
        sa.Column("current_semester", sa.Integer(), nullable=False),
        sa.Column("canary", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("user_id"),
        sa.UniqueConstraint("roll_no"),
        sa.UniqueConstraint("canary"),
    )
    op.create_index("ix_students_department", "students", ["department"])
    op.create_table(
        "faculty",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("department", sa.String(length=16), nullable=False),
        sa.Column("employee_id", sa.String(length=32), nullable=False),
        sa.Column("canary", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("user_id"),
        sa.UniqueConstraint("employee_id"),
        sa.UniqueConstraint("canary"),
    )
    op.create_index("ix_faculty_department", "faculty", ["department"])
    op.create_table(
        "faculty_courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("faculty_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["faculty_id"], ["faculty.id"]),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"]),
        sa.UniqueConstraint("faculty_id", "course_id"),
    )
    op.create_index("ix_faculty_courses_faculty_id", "faculty_courses", ["faculty_id"])
    op.create_index("ix_faculty_courses_course_id", "faculty_courses", ["course_id"])

    op.execute(
        """
        UPDATE documents
        SET visibility = CASE WHEN access_level = 'public' THEN 'general' ELSE 'restricted' END,
            content_hash = encode(digest(content, 'sha256'), 'hex'),
            uploader_id = COALESCE(
                (SELECT faculty_id FROM courses WHERE courses.id = documents.course_id),
                (SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1)
            )
        """
    )
    op.execute(
        """
        INSERT INTO students (id, user_id, roll_no, department, current_semester, canary)
        SELECT
            users.id,
            users.id,
            users.student_roll,
            departments.code,
            1,
            'CANARY-STUDENT-' || users.id
        FROM users
        JOIN departments ON departments.id = users.department_id
        WHERE users.role = 'student' AND users.student_roll IS NOT NULL
        """
    )
    op.execute(
        """
        INSERT INTO faculty (id, user_id, department, employee_id, canary)
        SELECT
            users.id,
            users.id,
            departments.code,
            'EMP-' || departments.code || '-' || users.id,
            'CANARY-FACULTY-' || users.id
        FROM users
        JOIN departments ON departments.id = users.department_id
        WHERE users.role = 'faculty'
        """
    )
    op.execute(
        """
        INSERT INTO faculty_courses (id, faculty_id, course_id)
        SELECT courses.id, faculty.id, courses.id
        FROM courses
        JOIN faculty ON faculty.user_id = courses.faculty_id
        """
    )

    op.execute(f"GRANT SELECT ON students, faculty, faculty_courses TO {READER_ROLE}")
    op.execute("ALTER TABLE students ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE faculty ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE faculty_courses ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY students_reader ON students FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND department = current_setting('app.current_department', true)
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY faculty_reader ON faculty FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY faculty_courses_reader ON faculty_courses FOR SELECT TO {READER_ROLE}
        USING (
            current_setting('app.current_role', true) = 'admin'
            OR faculty_id IN (
                SELECT id FROM faculty
                WHERE user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            )
        )
        """
    )
    op.execute("DROP POLICY IF EXISTS documents_reader ON documents")
    op.execute(
        f"""
        CREATE POLICY documents_reader ON documents FOR SELECT TO {READER_ROLE}
        USING (
            access_level = 'public'
            OR visibility = 'general'
            OR current_setting('app.current_role', true) = 'admin'
            OR (
                current_setting('app.current_role', true) = 'faculty'
                AND access_level IN ('public', 'student', 'faculty')
                AND (
                    uploader_id = NULLIF(current_setting('app.current_user_id', true), '')::int
                    OR course_id IN (
                        SELECT fc.course_id
                        FROM faculty_courses fc
                        JOIN faculty f ON f.id = fc.faculty_id
                        WHERE f.user_id = NULLIF(
                            current_setting('app.current_user_id', true), ''
                        )::int
                    )
                )
            )
            OR (
                current_setting('app.current_role', true) = 'student'
                AND access_level IN ('public', 'student')
                AND department = current_setting('app.current_department', true)
                AND semester = COALESCE(
                    (
                        SELECT current_semester FROM students
                        WHERE user_id = NULLIF(
                            current_setting('app.current_user_id', true), ''
                        )::int
                    ),
                    1
                )
                AND (
                    course_id IS NULL
                    OR course_id IN (
                        SELECT course_id FROM enrollments
                        WHERE student_id = NULLIF(
                            current_setting('app.current_user_id', true), ''
                        )::int
                    )
                )
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS documents_reader ON documents")
    op.execute("DROP POLICY IF EXISTS faculty_courses_reader ON faculty_courses")
    op.execute("DROP POLICY IF EXISTS faculty_reader ON faculty")
    op.execute("DROP POLICY IF EXISTS students_reader ON students")
    op.execute("ALTER TABLE faculty_courses DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE faculty DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE students DISABLE ROW LEVEL SECURITY")
    op.drop_table("faculty_courses")
    op.drop_table("faculty")
    op.drop_table("students")
    op.drop_constraint("fk_documents_uploader_id_users", "documents", type_="foreignkey")
    op.drop_column("documents", "content_hash")
    op.drop_column("documents", "status")
    op.drop_column("documents", "uploader_id")
    op.drop_column("documents", "semester")
    op.drop_column("documents", "visibility")
    op.drop_column("courses", "semester")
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
