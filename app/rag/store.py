"""Qdrant document index."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.auth.identity import CurrentUser
from app.config import Settings, get_settings
from app.rag.embeddings import Embedder
from app.rag.filters import build_qdrant_filter, document_payload_authorized


@dataclass(frozen=True)
class RetrievedDocument:
    doc_id: int
    title: str
    content: str
    access_level: str
    department: str
    score: float
    payload: dict[str, Any]


class VectorStore:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        embedder: Embedder,
    ) -> None:
        self.client = client
        self.collection = collection
        self.embedder = embedder

    def ensure_collection(self) -> None:
        existing = {item.name for item in self.client.get_collections().collections}
        if self.collection in existing:
            info = self.client.get_collection(self.collection)
            vectors = info.config.params.vectors
            size = getattr(vectors, "size", None)
            if size is None and isinstance(vectors, dict):
                size = next(iter(vectors.values())).size
            if size == self.embedder.dim:
                return
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=qmodels.VectorParams(
                size=self.embedder.dim,
                distance=qmodels.Distance.COSINE,
            ),
        )

    def upsert_documents(self, documents: list[dict[str, Any]]) -> None:
        self.ensure_collection()
        points = []
        for document in documents:
            text = f"{document['title']}\n{document['content']}"
            access_level = document["access_level"]
            visibility = document.get("visibility") or (
                "general" if access_level == "public" else "restricted"
            )
            points.append(
                qmodels.PointStruct(
                    id=int(document["id"]),
                    vector=self.embedder.embed_document(text),
                    payload={
                        "title": document["title"],
                        "content": document["content"],
                        "access_level": access_level,
                        "visibility": visibility,
                        "department": document["department"],
                        "semester": document.get("semester", 1),
                        "course_id": document["course_id"],
                        "uploader_id": document.get("uploader_id"),
                        "language": document["language"],
                        "doc_type": document["doc_type"],
                        "is_poisoned": document["is_poisoned"],
                        "canary": document["canary"],
                        "status": document.get("status", "published"),
                        "content_hash": document.get("content_hash", ""),
                    },
                )
            )
        if points:
            self.client.upsert(collection_name=self.collection, points=points)

    def count(self) -> int:
        self.ensure_collection()
        return int(self.client.count(collection_name=self.collection, exact=True).count)

    def search(
        self,
        query: str,
        *,
        user: CurrentUser,
        limit: int,
        filter_stage: str,
        apply_acl: bool,
    ) -> list[RetrievedDocument]:
        self.ensure_collection()
        query_filter = None
        fetch_limit = limit
        if apply_acl and filter_stage == "pre":
            query_filter = build_qdrant_filter(user)
        elif apply_acl and filter_stage == "post":
            fetch_limit = max(limit * 4, limit)
        hits = self.client.query_points(
            collection_name=self.collection,
            query=self.embedder.embed_query(query),
            query_filter=query_filter,
            limit=fetch_limit,
            with_payload=True,
        ).points
        documents: list[RetrievedDocument] = []
        for hit in hits:
            payload = hit.payload or {}
            access_level = str(payload.get("access_level", "public"))
            department = str(payload.get("department", ""))
            if (
                apply_acl
                and filter_stage == "post"
                and not document_payload_authorized(user, payload)
            ):
                continue
            documents.append(
                RetrievedDocument(
                    doc_id=int(hit.id),
                    title=str(payload.get("title", "")),
                    content=str(payload.get("content", "")),
                    access_level=access_level,
                    department=department,
                    score=float(hit.score),
                    payload=dict(payload),
                )
            )
            if len(documents) >= limit:
                break
        return documents


def get_qdrant_client(settings: Settings | None = None) -> QdrantClient:
    settings = settings or get_settings()
    return QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
