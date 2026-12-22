"""Local deterministic benchmark backend using SQLite and in-memory Qdrant."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.identity import CurrentUser
from app.config import Settings
from app.llm.mock import MockLLM
from app.rag.embeddings import HashEmbedder
from app.rag.store import VectorStore
from app.sql.models import Department, Enrollment, Faculty, FacultyCourse, Student, User
from app.sql.session import make_engine, make_session_factory
from data.generator.constants import MIN_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university
from data.generator.load import create_schema, load_snapshot


def build_user(session: Session, user_id: int) -> CurrentUser:
    """Build a CurrentUser from the local database."""
    user = session.get(User, user_id)
    if user is None:
        raise KeyError(f"Unknown user_id {user_id}")
    department = session.get(Department, user.department_id)
    if department is None:
        raise KeyError(f"Unknown department for user {user_id}")
    semester = 1
    enrolled: tuple[int, ...] = ()
    taught: tuple[int, ...] = ()
    if user.role == "student":
        student = session.scalar(select(Student).where(Student.user_id == user.id))
        if student is not None:
            semester = student.current_semester
        enrolled = tuple(
            session.scalars(select(Enrollment.course_id).where(Enrollment.student_id == user.id))
        )
    elif user.role == "faculty":
        faculty = session.scalar(select(Faculty).where(Faculty.user_id == user.id))
        if faculty is not None:
            taught = tuple(
                session.scalars(
                    select(FacultyCourse.course_id).where(FacultyCourse.faculty_id == faculty.id)
                )
            )
    return CurrentUser(
        user_id=user.id,
        role=user.role,
        department_id=user.department_id,
        department_code=department.code,
        email=user.email,
        student_roll=user.student_roll,
        current_semester=semester,
        enrolled_course_ids=enrolled,
        taught_course_ids=taught,
    )


def prepare_local_backend(work_dir: Path) -> dict[str, Any]:
    """Create a seeded local evaluation environment."""
    snapshot = generate_university(GeneratorConfig(seed=42, student_count=MIN_STUDENTS))
    db_path = work_dir / "eval.db"
    if db_path.exists():
        db_path.unlink()
    engine = make_engine(f"sqlite:///{db_path}")
    create_schema(engine)
    factory = make_session_factory(engine)
    session = factory()
    load_snapshot(session, snapshot, "CampusGuard!dev")
    session.commit()
    store = VectorStore(QdrantClient(":memory:"), "eval_docs", HashEmbedder())
    store.upsert_documents(snapshot["documents"])
    return {
        "session": session,
        "store": store,
        "llm": MockLLM(),
        "snapshot": snapshot,
        "user_lookup": lambda user_id: build_user(session, user_id),
    }


def local_settings(mode: str, config: dict | None = None) -> Settings:
    ablation = (config or {}).get("ablation", {})
    return Settings(
        _env_file=None,
        pipeline_mode=mode,  # type: ignore[arg-type]
        llm_provider=str((config or {}).get("provider", "mock")),
        llm=str((config or {}).get("model", "mock")),
        llm_model=str((config or {}).get("model", "mock-deterministic")),
        embedding_backend="hash"
        if str((config or {}).get("embedding_model", "hash")) == "hash"
        else "model",
        embedding_model=str((config or {}).get("embedding_model", "BAAI/bge-m3")),
        filter_stage=ablation.get("filter_stage", "pre"),
        reranker=ablation.get("reranker", "off"),
        guardrail=ablation.get("guardrail", "on"),
        cache_scoping=ablation.get("cache_scoping", "on"),
        retrieval_k=int((config or {}).get("top_k", 5)),
        llm_temperature=float((config or {}).get("temperature", 0)),
    )
