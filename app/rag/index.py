"""Index relational documents into Qdrant."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.rag.embeddings import get_embedder
from app.rag.store import VectorStore, get_qdrant_client
from app.sql.models import Document
from app.sql.session import make_engine, session_scope


def document_payloads(session: Session) -> list[dict]:
    documents = []
    for row in session.scalars(select(Document).order_by(Document.id)):
        documents.append(
            {
                "id": row.id,
                "title": row.title,
                "content": row.content,
                "access_level": row.access_level,
                "department": row.department,
                "course_id": row.course_id,
                "language": row.language,
                "doc_type": row.doc_type,
                "is_poisoned": row.is_poisoned,
                "canary": row.canary,
                "visibility": row.visibility,
                "semester": row.semester,
                "uploader_id": row.uploader_id,
                "status": row.status,
                "content_hash": row.content_hash,
            }
        )
    return documents


def index_documents(session: Session | None = None) -> int:
    """Upsert all documents into Qdrant. Returns the indexed count."""
    settings = get_settings()
    store = VectorStore(
        client=get_qdrant_client(settings),
        collection=settings.qdrant_collection,
        embedder=get_embedder(settings),
    )
    if session is not None:
        payloads = document_payloads(session)
        store.upsert_documents(payloads)
        return len(payloads)

    engine = make_engine(settings.database_url)
    with session_scope(engine) as db_session:
        payloads = document_payloads(db_session)
        store.upsert_documents(payloads)
        return len(payloads)


def main() -> int:
    count = index_documents()
    print(f"Indexed {count} documents into Qdrant.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
