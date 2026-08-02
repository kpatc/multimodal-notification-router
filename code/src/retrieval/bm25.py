from __future__ import annotations

from collections import Counter, defaultdict
import math


def tokenize(text: str) -> list[str]:
    return [token for token in text.lower().split() if token]


class BM25Retriever:
    def __init__(self, documents: dict[str, str]) -> None:
        self.documents = documents
        self.term_freqs = {doc_id: Counter(tokenize(text)) for doc_id, text in documents.items()}
        self.doc_lengths = {doc_id: sum(counter.values()) for doc_id, counter in self.term_freqs.items()}
        self.avgdl = sum(self.doc_lengths.values()) / max(1, len(self.doc_lengths))
        self.doc_freqs = defaultdict(int)
        for counter in self.term_freqs.values():
            for token in counter:
                self.doc_freqs[token] += 1
        self.n_docs = max(1, len(self.documents))

    def score(self, query: str, doc_id: str) -> float:
        query_tokens = tokenize(query)
        counter = self.term_freqs.get(doc_id, Counter())
        doc_length = self.doc_lengths.get(doc_id, 0) or 1
        score = 0.0
        for token in query_tokens:
            freq = counter.get(token, 0)
            if not freq:
                continue
            df = self.doc_freqs.get(token, 0)
            idf = math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))
            denom = freq + 1.5 * (1 - 0.75 + 0.75 * doc_length / self.avgdl)
            score += idf * (freq * 2.5) / max(1e-9, denom)
        return score

    def top_k(self, query: str, k: int = 3) -> list[tuple[str, float]]:
        scored = [(doc_id, self.score(query, doc_id)) for doc_id in self.documents]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:k]
