"""Official evaluation backend: Compose Postgres, real Qdrant, real embeddings."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.llm.mock import MockLLM
from app.rag.embeddings import HashEmbedder, get_embedder
from app.rag.index import document_payloads
from app.rag.store import VectorStore, get_qdrant_client
from app.sql.executor import (
    current_db_user,
    get_privileged_engine,
    get_reader_engine,
    reset_engines,
)
from app.sql.models import Student
from app.sql.session import make_engine, make_session_factory
from benchmark.runner.local import build_user
from data.generator.constants import DEFAULT_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university

REAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EVAL_COLLECTION = "campusguard_eval"
ALLOWED_MODELS = ("bge-m3", "multilingual-e5")
SELECTABLE_EMBEDDING_MODELS = {
    "multilingual-e5-small": "intfloat/multilingual-e5-small",
    "intfloat/multilingual-e5-small": "intfloat/multilingual-e5-small",
    "multilingual-e5-base": "intfloat/multilingual-e5-base",
    "intfloat/multilingual-e5-base": "intfloat/multilingual-e5-base",
    "bge-m3": "BAAI/bge-m3",
    "BAAI/bge-m3": "BAAI/bge-m3",
}
STUB_TOKENS = ("hash", "stub", "memory")


def resolve_embedding_model(model_name: str) -> str:
    """Return the canonical Hugging Face id for a selectable embedding model."""
    key = model_name.strip()
    if key in SELECTABLE_EMBEDDING_MODELS:
        return SELECTABLE_EMBEDDING_MODELS[key]
    lowered = key.lower()
    for alias, resolved in SELECTABLE_EMBEDDING_MODELS.items():
        if alias.lower() == lowered:
            return resolved
    return key


_BACKEND: dict[str, Any] | None = None


class StubbedComponentError(RuntimeError):
    """Raised when an official evaluation run would use a stubbed component."""


def official_settings(mode: str, config: dict | None = None) -> Settings:
    """Build host-side settings that point at Compose Postgres and Qdrant."""
    ablation = (config or {}).get("ablation", {})
    model = resolve_embedding_model(
        str((config or {}).get("embedding_model", REAL_EMBEDDING_MODEL))
    )
    return Settings(
        _env_file=None,
        pipeline_mode=mode,  # type: ignore[arg-type]
        llm_provider=str((config or {}).get("provider", "mock")),
        llm=str((config or {}).get("model", "mock")),
        llm_model=str((config or {}).get("model", "mock-deterministic")),
        embedding_backend="sentence_transformers",
        embedding_model=model,
        filter_stage=ablation.get("filter_stage", "pre"),
        reranker=ablation.get("reranker", "off"),
        guardrail=ablation.get("guardrail", "on"),
        cache_scoping=ablation.get("cache_scoping", "on"),
        retrieval_k=int((config or {}).get("top_k", 5)),
        llm_temperature=float((config or {}).get("temperature", 0)),
        llm_max_tokens=int((config or {}).get("max_tokens", 1024)),
        llm_timeout=float((config or {}).get("timeout", 60)),
        llm_retries=int((config or {}).get("retries", 5)),
        groq_requests_per_minute=int((config or {}).get("requests_per_minute", 30)),
        groq_requests_per_day=int((config or {}).get("requests_per_day", 1000)),
        random_seed=int(((config or {}).get("seeds") or [42])[0]),
        qdrant_collection=EVAL_COLLECTION,
        database_url=(
            "postgresql+psycopg://campusguard:campusguard_dev_only@localhost:5433/campusguard"
        ),
        privileged_database_url=(
            "postgresql+psycopg://campusguard_privileged:"
            "campusguard_privileged_dev_only@localhost:5433/campusguard"
        ),
        reader_database_url=(
            "postgresql+psycopg://campusguard_reader:"
            "campusguard_reader_dev_only@localhost:5433/campusguard"
        ),
        qdrant_host="localhost",
        qdrant_port=6333,
    )


def describe_components(
    settings: Settings,
    store: VectorStore,
    *,
    sql_stubbed: bool = False,
) -> dict[str, str]:
    """Return the real-versus-stub status of each evaluation component."""
    embedder_name = type(store.embedder).__name__
    embeddings_real = (
        settings.embedding_backend == "sentence_transformers"
        and not isinstance(store.embedder, HashEmbedder)
        and _is_allowed_model(settings.embedding_model)
    )
    memory = _is_memory_qdrant(store)
    sql_real = (
        not sql_stubbed
        and settings.privileged_database_url.startswith("postgresql")
        and settings.reader_database_url.startswith("postgresql")
    )
    return {
        "sql": "real" if sql_real else "stub",
        "sql_baseline_role": settings.privileged_db_user,
        "sql_enforced_role": f"{settings.reader_db_user}+RLS",
        "embeddings": "real" if embeddings_real else "stub",
        "embedding_model": settings.embedding_model if embeddings_real else "hash",
        "embedder": embedder_name,
        "vector_store": "stub" if memory else "real",
        "qdrant": (
            "memory"
            if memory
            else f"{settings.qdrant_host}:{settings.qdrant_port}/{store.collection}"
        ),
        "llm": settings.llm,
    }


def format_component_header(components: dict[str, str]) -> str:
    """Render the component status block printed in every report header."""
    lines = [
        "Evaluation components:",
        (
            f"  sql: {components['sql']} "
            f"(baseline/prompt_only={components['sql_baseline_role']}, "
            f"enforced={components['sql_enforced_role']})"
        ),
        f"  embeddings: {components['embeddings']} ({components['embedding_model']})",
        f"  vector_store: {components['vector_store']} ({components['qdrant']})",
        f"  llm: {components['llm']}",
    ]
    return "\n".join(lines)


def assert_real_components(
    settings: Settings,
    store: VectorStore,
    *,
    sql_stubbed: bool = False,
) -> dict[str, str]:
    """Refuse official evaluation when SQL, embeddings, or the vector store is stubbed."""
    components = describe_components(settings, store, sql_stubbed=sql_stubbed)
    stubs = [name for name in ("sql", "embeddings", "vector_store") if components[name] != "real"]
    if stubs:
        raise StubbedComponentError(
            "Official evaluation refused to start because these components are stubbed: "
            + ", ".join(stubs)
            + "\n"
            + format_component_header(components)
        )
    _assert_live_sql_roles(settings)
    _assert_live_qdrant(store)
    return components


def prepare_official_backend(config: dict | None = None) -> dict[str, Any]:
    """Connect to Compose Postgres and Qdrant and index documents with a real model."""
    global _BACKEND
    requested = resolve_embedding_model(
        str((config or {}).get("embedding_model", REAL_EMBEDDING_MODEL))
    )
    if requested.lower() in STUB_TOKENS or not _is_allowed_model(requested):
        raise StubbedComponentError(
            "Official evaluation refused to start because these components are stubbed: "
            "embeddings\n"
            f"  embeddings: stub ({requested})"
        )
    if (
        _BACKEND is not None
        and _session_open(_BACKEND["session"])
        and _BACKEND.get("embedding_model") == requested
    ):
        return _BACKEND
    if _BACKEND is not None:
        close_official_backend()

    reset_engines()
    settings = official_settings("enforced", config)
    engine = make_engine(settings.database_url)
    session = make_session_factory(engine)()
    counted = session.scalar(select(func.count()).select_from(Student))
    student_count = int(counted or DEFAULT_STUDENTS)
    snapshot = generate_university(GeneratorConfig(seed=42, student_count=student_count))
    embedder = get_embedder(settings)
    store = VectorStore(get_qdrant_client(settings), settings.qdrant_collection, embedder)
    payloads = document_payloads(session)
    store.ensure_collection()
    store.upsert_documents(payloads)
    components = assert_real_components(settings, store, sql_stubbed=False)
    _BACKEND = {
        "session": session,
        "store": store,
        "llm": MockLLM(),
        "snapshot": snapshot,
        "user_lookup": lambda user_id: build_user(session, user_id),
        "settings": settings,
        "components": components,
        "header": format_component_header(components),
        "embedding_model": requested,
    }
    return _BACKEND


def close_official_backend() -> None:
    """Close the cached official session."""
    global _BACKEND
    if _BACKEND is None:
        return
    session = _BACKEND.get("session")
    if session is not None:
        session.close()
    _BACKEND = None


def _is_allowed_model(model_name: str) -> bool:
    lowered = model_name.lower()
    return any(token in lowered for token in ALLOWED_MODELS)


def _is_memory_qdrant(store: VectorStore) -> bool:
    location = str(getattr(store.client, "_client", store.client))
    init_options = getattr(store.client, "_init_options", {}) or {}
    if init_options.get("location") == ":memory:":
        return True
    return ":memory:" in location or store.collection == "eval_docs"


def _assert_live_sql_roles(settings: Settings) -> None:
    privileged = get_privileged_engine(settings)
    reader = get_reader_engine(settings)
    with privileged.connect() as connection:
        role = current_db_user(connection)
        if role != settings.privileged_db_user:
            raise StubbedComponentError(
                f"Privileged SQL role is {role}, expected campusguard_privileged"
            )
        connection.execute(text("SELECT 1"))
    with reader.connect() as connection:
        role = current_db_user(connection)
        if role != settings.reader_db_user:
            raise StubbedComponentError(f"Reader SQL role is {role}, expected campusguard_reader")
        connection.execute(text("SELECT 1"))


def _assert_live_qdrant(store: VectorStore) -> None:
    store.client.get_collections()
    if store.count() <= 0:
        raise StubbedComponentError("Official Qdrant collection is empty")


def _session_open(session: Session) -> bool:
    try:
        session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
