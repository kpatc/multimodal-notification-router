from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..config import Settings
from ..data import DatasetIndex
from ..models import Evidence, MessageRecord
from ..text import jaccard
from .bm25 import BM25Retriever
from .embeddings import EmbeddingService


@dataclass(slots=True)
class HybridHit:
    message_id: str
    score: float
    source: str


class HybridRetriever:
    def __init__(self, index: DatasetIndex, settings: Settings) -> None:
        self.index = index
        self.settings = settings
        self.embedding_service = EmbeddingService(settings)
        self.documents = {
            message.message_id: message.message_text or f"[{message.media_type or 'empty'} media message]"
            for message in index.history
        }
        self.bm25 = BM25Retriever(self.documents)
        ids = list(self.documents)
        vectors = self.embedding_service.embed_texts([self.documents[item] for item in ids])
        self.embeddings = dict(zip(ids, vectors))

    def top_k(self, message: MessageRecord, text: str, k: int | None = None) -> list[Evidence]:
        k = k or self.settings.top_k_history
        candidates: dict[str, HybridHit] = {}
        query_embedding = self.embedding_service.embed_text(text)

        def add_hits(doc_ids: Iterable[str], base_weight: float, source: str) -> None:
            for doc_id in doc_ids:
                doc_text = self.documents.get(doc_id, "")
                if not doc_text:
                    continue
                lexical = self.bm25.score(text, doc_id)
                semantic = self._semantic_score(query_embedding, doc_id)
                overlap = jaccard(set(text.lower().split()), set(doc_text.lower().split()))
                score = base_weight + lexical + semantic + overlap
                current = candidates.get(doc_id)
                if current is None or score > current.score:
                    candidates[doc_id] = HybridHit(doc_id, score, source)

        add_hits([item.message_id for item in self.index.history_by_user.get(message.user_id, [])[:20]], 2.5, "same_user")
        if message.business_id:
            add_hits([item.message_id for item in self.index.history_by_business.get(message.business_id, [])[:20]], 2.3, "same_business")
        if message.sender_user_id:
            add_hits([item.message_id for item in self.index.history_by_sender.get(message.sender_user_id, [])[:20]], 2.1, "same_sender")
        if message.group_id:
            add_hits([item.message_id for item in self.index.history_by_group.get(message.group_id, [])[:20]], 2.0, "same_group")

        add_hits([doc_id for doc_id, _ in self.bm25.top_k(text, k=10)], 1.0, "bm25")
        add_hits(self._embedding_top_k(query_embedding, k=10), 1.2, "embedding")

        # Stable canonical tie-break: the dataset contains repeated templates.
        # Prefer the earliest historical ID when relevance is identical instead
        # of returning a newer duplicate arbitrarily.
        ranked = sorted(candidates.values(), key=lambda item: (-round(item.score, 8), item.message_id))[:k]
        return [Evidence(message_id=item.message_id, score=item.score, source=item.source,
                         reason=self.documents.get(item.message_id, "")[:600]) for item in ranked]

    def _semantic_score(self, query_embedding: list[float], doc_id: str) -> float:
        doc_embedding = self.embeddings.get(doc_id)
        if not doc_embedding:
            return 0.0
        numerator = sum(a * b for a, b in zip(query_embedding, doc_embedding))
        return max(0.0, numerator)

    def _embedding_top_k(self, query_embedding: list[float], k: int = 10) -> list[str]:
        scored: list[tuple[str, float]] = []
        for doc_id, doc_embedding in self.embeddings.items():
            score = sum(a * b for a, b in zip(query_embedding, doc_embedding))
            scored.append((doc_id, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return [doc_id for doc_id, _ in scored[:k]]
