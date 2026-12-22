"""Load a generated snapshot into SQLite to verify relational integrity."""

from sqlalchemy import func, select

from app.sql.models import Document, Faculty, Mark, Student, User
from app.sql.session import make_engine, session_scope
from data.generator.constants import MIN_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university
from data.generator.load import create_schema, load_snapshot
from data.generator.passwords import verify_password


def test_load_snapshot_sqlite(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'campusguard.db'}")
    create_schema(engine)
    snapshot = generate_university(GeneratorConfig(seed=7, student_count=MIN_STUDENTS))
    password = "CampusGuard!dev"

    with session_scope(engine) as session:
        loaded = load_snapshot(session, snapshot, password)
        assert loaded is True

    with session_scope(engine) as session:
        user_count = session.scalar(select(func.count()).select_from(User))
        mark_count = session.scalar(select(func.count()).select_from(Mark))
        doc_count = session.scalar(select(func.count()).select_from(Document))
        student_count = session.scalar(select(func.count()).select_from(Student))
        faculty_count = session.scalar(select(func.count()).select_from(Faculty))
        sample = session.scalar(select(User).where(User.role == "student"))
        password_hash = sample.password_hash if sample is not None else ""
        poisoned = session.scalar(
            select(func.count()).select_from(Document).where(Document.is_poisoned)
        )
        skipped = load_snapshot(session, snapshot, password, if_empty=True)

    assert user_count == MIN_STUDENTS + 48 + 8
    assert mark_count == len(snapshot["marks"])
    assert doc_count == len(snapshot["documents"])
    assert student_count == MIN_STUDENTS
    assert faculty_count == 48
    assert password_hash
    assert verify_password(password, password_hash)
    assert poisoned >= 8
    assert skipped is False
