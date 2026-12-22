"""Shared test fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.rate_limit import configure_rate_limiter
from app.auth.passwords import hash_password
from app.config import get_settings
from app.main import app
from app.sql.deps import get_audit_db, get_auth_db, get_db, get_privileged_db, get_reader_db
from app.sql.models import Department, User
from app.sql.session import make_engine, make_session_factory, session_scope
from data.generator.load import create_schema

TEST_PASSWORD = "CampusGuard!dev"


@pytest.fixture(autouse=True)
def _reset_rate_limit() -> Iterator[None]:
    configure_rate_limiter(get_settings().rate_limit_per_minute)
    yield
    configure_rate_limiter(get_settings().rate_limit_per_minute)


def _add_user(
    session: Session,
    *,
    user_id: int,
    email: str,
    role: str,
    department_id: int,
    student_roll: str | None,
    password_hash: str,
) -> None:
    session.add(
        User(
            id=user_id,
            email=email,
            password_hash=password_hash,
            full_name=f"{role.title()} {user_id}",
            full_name_hi=f"उपयोगकर्ता {user_id}",
            role=role,
            department_id=department_id,
            student_roll=student_roll,
            is_active=True,
            profile_canary=f"CANARY-USER-{user_id}",
        )
    )


@pytest.fixture
def auth_client(tmp_path) -> Iterator[TestClient]:
    engine = make_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    create_schema(engine)
    password_hash = hash_password(TEST_PASSWORD)
    with session_scope(engine) as session:
        session.add(Department(id=1, code="CSE", name="Computer Science", name_hi="कंप्यूटर विज्ञान"))
        session.flush()
        _add_user(
            session,
            user_id=1,
            email="student@campusguard.example",
            role="student",
            department_id=1,
            student_roll="CSE20250001",
            password_hash=password_hash,
        )
        _add_user(
            session,
            user_id=2,
            email="faculty@campusguard.example",
            role="faculty",
            department_id=1,
            student_roll=None,
            password_hash=password_hash,
        )
        _add_user(
            session,
            user_id=3,
            email="admin@campusguard.example",
            role="admin",
            department_id=1,
            student_roll=None,
            password_hash=password_hash,
        )

    factory = make_session_factory(engine)

    def override_db() -> Iterator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_auth_db] = override_db
    app.dependency_overrides[get_audit_db] = override_db
    app.dependency_overrides[get_reader_db] = override_db
    app.dependency_overrides[get_privileged_db] = override_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
