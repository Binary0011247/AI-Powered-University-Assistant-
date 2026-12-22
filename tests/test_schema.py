"""Schema and migration artifacts exist."""

from pathlib import Path

from alembic.config import Config

from app.sql.models import Base

ROOT = Path(__file__).resolve().parents[1]


def test_expected_tables_registered() -> None:
    tables = set(Base.metadata.tables)
    assert tables == {
        "departments",
        "users",
        "courses",
        "enrollments",
        "exams",
        "marks",
        "attendance",
        "fees",
        "documents",
        "audit_logs",
        "students",
        "faculty",
        "faculty_courses",
    }


def test_initial_migration_exists() -> None:
    migration = ROOT / "migrations" / "versions" / "0001_initial_schema.py"
    assert migration.exists()
    text = migration.read_text(encoding="utf-8")
    assert "CANARY" not in text
    assert '"marks"' in text


def test_semester_acl_migration_exists() -> None:
    migration = ROOT / "migrations" / "versions" / "0003_semester_acl.py"
    assert migration.exists()
    text = migration.read_text(encoding="utf-8")
    assert "students" in text
    assert "faculty_courses" in text
    assert "visibility" in text
    assert "current_semester" in text


def test_alembic_package_is_not_shadowed() -> None:
    config = Config(str(ROOT / "alembic.ini"))
    assert config.get_main_option("script_location") == "migrations"
    assert not (ROOT / "alembic").exists()
