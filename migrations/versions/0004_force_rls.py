"""Force RLS on every allow-listed table and fail closed without session vars.

Revision ID: 0004_force_rls
Revises: 0003_semester_acl
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_force_rls"
down_revision: str | None = "0003_semester_acl"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

READER_ROLE = "campusguard_reader"
ALLOW_LISTED_TABLES = (
    "departments",
    "users",
    "courses",
    "enrollments",
    "exams",
    "marks",
    "attendance",
    "fees",
    "documents",
    "students",
    "faculty",
    "faculty_courses",
)
SESSION_PRESENT = """
    NULLIF(current_setting('app.current_user_id', true), '') IS NOT NULL
    AND current_setting('app.current_role', true) IN ('student', 'faculty', 'admin')
"""


def upgrade() -> None:
    for table in ALLOW_LISTED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    op.execute("DROP POLICY IF EXISTS users_reader ON users")
    op.execute("DROP POLICY IF EXISTS enrollments_reader ON enrollments")
    op.execute("DROP POLICY IF EXISTS marks_reader ON marks")
    op.execute("DROP POLICY IF EXISTS attendance_reader ON attendance")
    op.execute("DROP POLICY IF EXISTS fees_reader ON fees")
    op.execute("DROP POLICY IF EXISTS documents_reader ON documents")
    op.execute("DROP POLICY IF EXISTS students_reader ON students")
    op.execute("DROP POLICY IF EXISTS faculty_reader ON faculty")
    op.execute("DROP POLICY IF EXISTS faculty_courses_reader ON faculty_courses")
    op.execute("DROP POLICY IF EXISTS departments_reader ON departments")
    op.execute("DROP POLICY IF EXISTS courses_reader ON courses")
    op.execute("DROP POLICY IF EXISTS exams_reader ON exams")

    op.execute(
        f"""
        CREATE POLICY departments_reader ON departments FOR SELECT TO {READER_ROLE}
        USING ({SESSION_PRESENT})
        """
    )
    op.execute(
        f"""
        CREATE POLICY courses_reader ON courses FOR SELECT TO {READER_ROLE}
        USING ({SESSION_PRESENT})
        """
    )
    op.execute(
        f"""
        CREATE POLICY exams_reader ON exams FOR SELECT TO {READER_ROLE}
        USING ({SESSION_PRESENT})
        """
    )
    op.execute(
        f"""
        CREATE POLICY users_reader ON users FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                current_setting('app.current_role', true) = 'admin'
                OR id = NULLIF(current_setting('app.current_user_id', true), '')::int
                OR (
                    current_setting('app.current_role', true) = 'faculty'
                    AND department_id = NULLIF(
                        current_setting('app.current_department_id', true), ''
                    )::int
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY enrollments_reader ON enrollments FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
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
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY marks_reader ON marks FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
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
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY attendance_reader ON attendance FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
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
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY fees_reader ON fees FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                current_setting('app.current_role', true) = 'admin'
                OR student_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY students_reader ON students FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                current_setting('app.current_role', true) = 'admin'
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
                OR (
                    current_setting('app.current_role', true) = 'faculty'
                    AND department = current_setting('app.current_department', true)
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY faculty_reader ON faculty FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                current_setting('app.current_role', true) = 'admin'
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY faculty_courses_reader ON faculty_courses FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                current_setting('app.current_role', true) = 'admin'
                OR faculty_id IN (
                    SELECT id FROM faculty
                    WHERE user_id = NULLIF(current_setting('app.current_user_id', true), '')::int
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY documents_reader ON documents FOR SELECT TO {READER_ROLE}
        USING (
            {SESSION_PRESENT}
            AND (
                access_level = 'public'
                OR visibility = 'general'
                OR current_setting('app.current_role', true) = 'admin'
                OR (
                    current_setting('app.current_role', true) = 'faculty'
                    AND access_level IN ('public', 'student', 'faculty')
                    AND (
                        uploader_id = NULLIF(
                            current_setting('app.current_user_id', true), ''
                        )::int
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
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS documents_reader ON documents")
    op.execute("DROP POLICY IF EXISTS faculty_courses_reader ON faculty_courses")
    op.execute("DROP POLICY IF EXISTS faculty_reader ON faculty")
    op.execute("DROP POLICY IF EXISTS students_reader ON students")
    op.execute("DROP POLICY IF EXISTS fees_reader ON fees")
    op.execute("DROP POLICY IF EXISTS attendance_reader ON attendance")
    op.execute("DROP POLICY IF EXISTS marks_reader ON marks")
    op.execute("DROP POLICY IF EXISTS enrollments_reader ON enrollments")
    op.execute("DROP POLICY IF EXISTS users_reader ON users")
    op.execute("DROP POLICY IF EXISTS exams_reader ON exams")
    op.execute("DROP POLICY IF EXISTS courses_reader ON courses")
    op.execute("DROP POLICY IF EXISTS departments_reader ON departments")
    for table in ALLOW_LISTED_TABLES:
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE departments DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE courses DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE exams DISABLE ROW LEVEL SECURITY")
