"""BM25 scoring and reciprocal rank fusion for retrieval comparisons."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Split multilingual text into lowercase tokens."""
    return TOKEN_RE.findall(text.lower())


class BM25Index:
    """Okapi BM25 over a fixed document collection."""

    def __init__(
        self,
        documents: Sequence[tuple[int, str]],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.k1 = k1
        self.b = b
        self.doc_ids = [int(doc_id) for doc_id, _ in documents]
        self.tokenized = [tokenize(text) for _, text in documents]
        self.doc_len = [len(tokens) for tokens in self.tokenized]
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        self.doc_freq: Counter[str] = Counter()
        for tokens in self.tokenized:
            self.doc_freq.update(set(tokens))
        self.n_docs = len(self.doc_ids)

    def scores(self, query: str) -> dict[int, float]:
        """Return BM25 scores keyed by document id."""
        query_tokens = tokenize(query)
        scores = {doc_id: 0.0 for doc_id in self.doc_ids}
        if not query_tokens or not self.n_docs:
            return scores
        for doc_id, tokens, length in zip(self.doc_ids, self.tokenized, self.doc_len, strict=True):
            tf = Counter(tokens)
            score = 0.0
            for term in query_tokens:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                df = self.doc_freq[term]
                idf = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))
                denom = freq + self.k1 * (1.0 - self.b + self.b * length / (self.avgdl or 1.0))
                score += idf * (freq * (self.k1 + 1.0) / denom)
            scores[doc_id] = score
        return scores

    def ranked_ids(self, query: str, limit: int) -> list[int]:
        """Return document ids ordered by BM25 score."""
        ranked = sorted(self.scores(query).items(), key=lambda item: item[1], reverse=True)
        return [doc_id for doc_id, score in ranked[:limit] if score > 0.0]


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[int]],
    *,
    k: int = 60,
    limit: int | None = None,
) -> list[int]:
    """Fuse ranked id lists with reciprocal rank fusion."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[int(doc_id)] = scores.get(int(doc_id), 0.0) + 1.0 / (k + rank)
    fused = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    ids = [doc_id for doc_id, _ in fused]
    if limit is not None:
        return ids[:limit]
    return ids
