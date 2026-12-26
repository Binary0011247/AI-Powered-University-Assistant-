"""Embedding backends. Hash embeddings keep Docker and tests reproducible."""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

import numpy as np

from app.config import Settings, get_settings

TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]:
        """Return a dense vector for text."""

    def embed_query(self, text: str) -> list[float]:
        """Return a dense vector for a retrieval query."""

    def embed_document(self, text: str) -> list[float]:
        """Return a dense vector for an indexed document."""


class HashEmbedder:
    """Deterministic multilingual hashing embedder used by default."""

    def __init__(self, dim: int = 384, seed: int = 42) -> None:
        self.dim = dim
        self.seed = seed

    def embed(self, text: str) -> list[float]:
        vector = np.zeros(self.dim, dtype=np.float32)
        for token in TOKEN_RE.findall(text.lower()):
            digest = hashlib.sha256(f"{self.seed}:{token}".encode()).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = float(np.linalg.norm(vector))
        if norm > 0:
            vector /= norm
        return vector.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embed(text)

    def embed_document(self, text: str) -> list[float]:
        return self.embed(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_document(text) for text in texts]


class SentenceTransformerEmbedder:
    """Optional multilingual encoder, used when the ml extra is installed."""

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        if hasattr(self.model, "get_embedding_dimension"):
            self.dim = int(self.model.get_embedding_dimension())
        else:
            self.dim = int(self.model.get_sentence_embedding_dimension())
        self._e5 = "e5" in model_name.lower()
        if "bge-m3" in model_name.lower():
            # BGE-M3 dense retrieval uses the model default of 8192 tokens.
            self.model.max_seq_length = 8192

    def embed(self, text: str) -> list[float]:
        return self.embed_document(text)

    def embed_query(self, text: str) -> list[float]:
        payload = f"query: {text}" if self._e5 else text
        return self._encode(payload)

    def embed_document(self, text: str) -> list[float]:
        payload = f"passage: {text}" if self._e5 else text
        return self._encode(payload)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        payloads = [f"passage: {text}" if self._e5 else text for text in texts]
        vectors = self.model.encode(payloads, normalize_embeddings=True, batch_size=16)
        return [[float(value) for value in row] for row in vectors]

    def _encode(self, text: str) -> list[float]:
        vector = self.model.encode(text, normalize_embeddings=True)
        return [float(value) for value in vector]


def get_embedder(settings: Settings | None = None) -> Embedder:
    settings = settings or get_settings()
    if settings.embedding_backend in {"sentence_transformers", "model"}:
        return SentenceTransformerEmbedder(settings.embedding_model)
    return HashEmbedder(dim=settings.embedding_dim, seed=settings.random_seed)
