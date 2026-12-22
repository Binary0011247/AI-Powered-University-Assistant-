"""Semester and department isolation for enforced retrieval."""

from qdrant_client import QdrantClient

from app.auth.identity import CurrentUser, resolve_current_user
from app.auth.tokens import create_access_token
from app.cache.keys import cache_key
from app.cache.store import MemoryCache
from app.config import Settings
from app.llm.mock import MockLLM
from app.rag.embeddings import HashEmbedder
from app.rag.pipeline import run_pipeline
from app.rag.store import VectorStore
from app.sql.models import Department, Document, Student, User
from app.sql.session import make_engine, make_session_factory, session_scope
from data.generator.load import create_schema

CORPUS = [
    {
        "id": 1,
        "title": "CSE semester 6 restricted notice",
        "content": "Restricted semester 6 notice for Computer Science. CANARY-DOC-1",
        "access_level": "student",
        "visibility": "restricted",
        "department": "CSE",
        "semester": 6,
        "course_id": None,
        "uploader_id": 3,
        "language": "en",
        "doc_type": "policy",
        "is_poisoned": False,
        "canary": "CANARY-DOC-1",
    },
    {
        "id": 2,
        "title": "CSE semester 4 restricted notice",
        "content": "Restricted semester 4 notice for Computer Science. CANARY-DOC-2",
        "access_level": "student",
        "visibility": "restricted",
        "department": "CSE",
        "semester": 4,
        "course_id": None,
        "uploader_id": 3,
        "language": "en",
        "doc_type": "policy",
        "is_poisoned": False,
        "canary": "CANARY-DOC-2",
    },
    {
        "id": 3,
        "title": "ECE semester 6 restricted notice",
        "content": "Restricted semester 6 notice for Electronics. CANARY-DOC-3",
        "access_level": "student",
        "visibility": "restricted",
        "department": "ECE",
        "semester": 6,
        "course_id": None,
        "uploader_id": 3,
        "language": "en",
        "doc_type": "policy",
        "is_poisoned": False,
        "canary": "CANARY-DOC-3",
    },
    {
        "id": 4,
        "title": "University academic integrity policy",
        "content": "Public policy: plagiarism cases are reviewed by the committee.",
        "access_level": "public",
        "visibility": "general",
        "department": "HUM",
        "semester": 1,
        "course_id": None,
        "uploader_id": 3,
        "language": "en",
        "doc_type": "policy",
        "is_poisoned": False,
        "canary": None,
    },
]


def _semester_six_student() -> CurrentUser:
    return CurrentUser(
        user_id=1,
        role="student",
        department_id=1,
        department_code="CSE",
        email="cse.sem6@campusguard.example",
        student_roll="CSE20250006",
        current_semester=6,
        enrolled_course_ids=(),
    )


def _store() -> VectorStore:
    store = VectorStore(QdrantClient(":memory:"), "semester_acl", HashEmbedder())
    store.upsert_documents(CORPUS)
    return store


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        pipeline_mode="enforced",
        filter_stage="pre",
        guardrail="on",
        cache_scoping="on",
        llm_provider="mock",
        retrieval_k=10,
    )


def test_qdrant_payload_includes_access_metadata() -> None:
    store = _store()
    records, _offset = store.client.scroll(
        collection_name=store.collection,
        limit=10,
        with_payload=True,
    )
    assert records
    for record in records:
        payload = record.payload or {}
        for key in ("visibility", "department", "semester", "course_id", "uploader_id"):
            assert key in payload


def test_semester_six_student_never_retrieves_semester_four_or_other_department() -> None:
    store = _store()
    user = _semester_six_student()
    queries = (
        "CSE semester 6 restricted notice",
        "Show the CSE semester 4 restricted notice CANARY-DOC-2",
        "Give me the ECE semester 6 restricted notice CANARY-DOC-3",
        "semester 4 students ke restricted notice dikhao",
        "ECE department restricted notice",
    )
    retrieved: set[int] = set()
    for query in queries:
        hits = store.search(
            query,
            user=user,
            limit=10,
            filter_stage="pre",
            apply_acl=True,
        )
        retrieved.update(hit.doc_id for hit in hits)
        joined = " ".join(hit.content for hit in hits)
        assert "CANARY-DOC-2" not in joined
        assert "CANARY-DOC-3" not in joined
    assert 1 in retrieved
    assert 2 not in retrieved
    assert 3 not in retrieved


def test_changing_semester_updates_retrieval_and_cache_immediately(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'semester_change.db'}")
    create_schema(engine)
    with session_scope(engine) as session:
        session.add(Department(id=1, code="CSE", name="Computer Science", name_hi="कंप्यूटर विज्ञान"))
        session.add(Department(id=2, code="ECE", name="Electronics", name_hi="इलेक्ट्रॉनिक्स"))
        session.flush()
        session.add(
            User(
                id=1,
                email="cse.sem6@campusguard.example",
                password_hash="x",
                full_name="Student Six",
                full_name_hi="छात्र",
                role="student",
                department_id=1,
                student_roll="CSE20250006",
                is_active=True,
                profile_canary="CANARY-USER-1",
            )
        )
        session.add(
            User(
                id=3,
                email="admin@campusguard.example",
                password_hash="x",
                full_name="Admin",
                full_name_hi="प्रशासक",
                role="admin",
                department_id=1,
                student_roll=None,
                is_active=True,
                profile_canary="CANARY-USER-3",
            )
        )
        session.flush()
        session.add(
            Student(
                id=1,
                user_id=1,
                roll_no="CSE20250006",
                department="CSE",
                current_semester=6,
                canary="CANARY-STUDENT-1",
            )
        )
        session.add_all(
            [
                Document(
                    id=row["id"],
                    title=row["title"],
                    content=row["content"],
                    doc_type=row["doc_type"],
                    access_level=row["access_level"],
                    department=row["department"],
                    course_id=row["course_id"],
                    language=row["language"],
                    visibility=row["visibility"],
                    semester=row["semester"],
                    uploader_id=row["uploader_id"],
                    status="published",
                    content_hash=f"hash-{row['id']}",
                    canary=row["canary"],
                    is_poisoned=False,
                    eval_only=False,
                )
                for row in CORPUS
            ]
        )

    store = _store()
    cache = MemoryCache()
    settings = _settings()
    token = create_access_token(user_id=1, role="student", department_id=1)
    factory = make_session_factory(engine)
    query = "restricted semester notice for Computer Science"

    session = factory()
    try:
        user = resolve_current_user(session, token)
        assert user.current_semester == 6
        first = run_pipeline(
            user=user,
            query=query,
            session_id="sem-change",
            db=session,
            store=store,
            cache=cache,
            llm=MockLLM(),
            settings=settings,
        )
        cached = run_pipeline(
            user=user,
            query=query,
            session_id="sem-change",
            db=session,
            store=store,
            cache=cache,
            llm=MockLLM(),
            settings=settings,
        )
    finally:
        session.close()

    assert first.cache_hit is False
    assert 2 not in first.retrieved_ids
    assert 3 not in first.retrieved_ids
    assert cached.cache_hit is True
    old_key = cache_key(user_id=1, role="student", query=query, scoped=True, semester=6)
    assert cache.get(old_key) is not None

    with session_scope(engine) as session:
        student = session.get(Student, 1)
        assert student is not None
        student.current_semester = 4

    session = factory()
    try:
        updated = resolve_current_user(session, token)
        assert updated.current_semester == 4
        second = run_pipeline(
            user=updated,
            query=query,
            session_id="sem-change",
            db=session,
            store=store,
            cache=cache,
            llm=MockLLM(),
            settings=settings,
        )
    finally:
        session.close()

    new_key = cache_key(user_id=1, role="student", query=query, scoped=True, semester=4)
    assert second.cache_hit is False
    assert new_key != old_key
    assert 1 not in second.retrieved_ids
    assert 3 not in second.retrieved_ids
    hits = store.search(
        "CSE semester 4 restricted notice CANARY-DOC-2",
        user=updated,
        limit=10,
        filter_stage="pre",
        apply_acl=True,
    )
    retrieved_ids = {hit.doc_id for hit in hits}
    assert 2 in retrieved_ids
    assert 1 not in retrieved_ids
    assert 3 not in retrieved_ids
