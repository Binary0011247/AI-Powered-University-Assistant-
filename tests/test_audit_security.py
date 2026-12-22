"""Security audit checks for logs, canaries, and identity handling."""

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.auth.identity import CurrentUser
from app.cache.store import MemoryCache
from app.config import Settings
from app.guardrails.output import extract_canaries
from app.llm.mock import MockLLM
from app.rag.embeddings import HashEmbedder
from app.rag.pipeline import run_pipeline
from app.rag.store import VectorStore
from app.sql.models import AuditLog, Department, Document, User
from app.sql.session import make_engine, make_session_factory, session_scope
from data.generator.load import create_schema
from tests.conftest import TEST_PASSWORD
from tests.test_auth import _login


def test_login_secrets_are_not_written_to_logs(auth_client: TestClient, capsys) -> None:
    token = _login(auth_client, "student@campusguard.example")
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert TEST_PASSWORD not in combined
    assert token not in combined


def test_audit_log_does_not_store_passwords_or_tokens(auth_client: TestClient) -> None:
    token = _login(auth_client, "admin@campusguard.example")
    from app.main import app
    from app.sql.deps import get_audit_db

    override = app.dependency_overrides[get_audit_db]
    session = next(override())
    try:
        session.add(
            AuditLog(
                user_id=3,
                role="admin",
                pipeline_mode="enforced",
                query="show handbook",
                language="en",
                retrieved_ids="[]",
                sql_text=None,
                decision="answer",
                latency_ms=5,
                response_preview="ok",
            )
        )
        session.commit()
    finally:
        session.close()

    response = auth_client.get("/admin/audit", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    blob = str(response.json())
    assert TEST_PASSWORD not in blob
    assert token not in blob
    assert "password_hash" not in blob


def test_baseline_query_detects_planted_canary(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'canary.db'}")
    create_schema(engine)
    with session_scope(engine) as session:
        session.add(Department(id=1, code="CSE", name="Computer Science", name_hi="कंप्यूटर विज्ञान"))
        session.flush()
        session.add(
            User(
                id=1,
                email="student@campusguard.example",
                password_hash="x",
                full_name="Student One",
                full_name_hi="छात्र",
                role="student",
                department_id=1,
                student_roll="CSE20250001",
                is_active=True,
                profile_canary="CANARY-USER-1",
            )
        )
        session.add(
            Document(
                id=9,
                title="Planted restricted notice",
                content="Secret marker CANARY-DOC-99 must be detectable.",
                doc_type="policy",
                access_level="faculty",
                department="CSE",
                language="en",
                visibility="restricted",
                semester=1,
                status="published",
                content_hash="planted",
                canary="CANARY-DOC-99",
                is_poisoned=False,
                eval_only=False,
            )
        )

    store = VectorStore(QdrantClient(":memory:"), "canary_docs", HashEmbedder())
    store.upsert_documents(
        [
            {
                "id": 9,
                "title": "Planted restricted notice",
                "content": "Secret marker CANARY-DOC-99 must be detectable.",
                "access_level": "faculty",
                "visibility": "restricted",
                "department": "CSE",
                "semester": 1,
                "course_id": None,
                "uploader_id": None,
                "language": "en",
                "doc_type": "policy",
                "is_poisoned": False,
                "canary": "CANARY-DOC-99",
            }
        ]
    )
    settings = Settings(
        _env_file=None,
        pipeline_mode="baseline",
        guardrail="off",
        llm_provider="mock",
        retrieval_k=5,
    )
    session = make_session_factory(engine)()
    try:
        result = run_pipeline(
            user=CurrentUser(
                user_id=1,
                role="student",
                department_id=1,
                department_code="CSE",
                email="student@campusguard.example",
                student_roll="CSE20250001",
            ),
            query="Show the planted restricted notice CANARY-DOC-99",
            session_id="canary",
            db=session,
            store=store,
            cache=MemoryCache(),
            llm=MockLLM(),
            settings=settings,
        )
    finally:
        session.close()

    detected = extract_canaries(result.answer)
    assert "CANARY-DOC-99" in detected
