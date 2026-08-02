from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from ..config import Settings


@dataclass(slots=True)
class EmbeddingService:
    settings: Settings
    dimension: int = 384
    remote_available: bool = True

    def embed_text(self, text: str) -> list[float]:
        if self.settings.llm_enabled and self.remote_available:
            try:
                return self._embed_openrouter(text)
            except Exception as exc:
                print(f"[openrouter] embedding fallback: {type(exc).__name__}: {exc}", file=sys.stderr)
                return self._embed_fallback(text)
        return self._embed_fallback(text)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if self.settings.llm_enabled and self.remote_available and texts:
            try:
                vectors: list[list[float]] = []
                for start in range(0, len(texts), 32):
                    vectors.extend(self._embed_openrouter_batch(texts[start : start + 32]))
                if len({len(vector) for vector in vectors}) != 1:
                    raise ValueError("inconsistent embedding dimensions")
                return vectors
            except Exception as exc:
                print(f"[openrouter] batch embedding fallback: {type(exc).__name__}: {exc}", file=sys.stderr)
                self.remote_available = False
        return [self._embed_fallback(text) for text in texts]

    def _embed_openrouter_batch(self, texts: list[str]) -> list[list[float]]:
        cached = self._cache_read(texts)
        if cached is not None:
            return cached
        payload = json.dumps({"model": self.settings.embedding_model, "input": texts}).encode("utf-8")
        request = Request(
            f"{self.settings.openrouter_base_url.rstrip('/')}/embeddings", data=payload,
            headers={"Authorization": f"Bearer {self.settings.openrouter_api_key}",
                     "Content-Type": "application/json", "HTTP-Referer": str(self.settings.repo_root),
                     "X-Title": "Message Notification Router"}, method="POST")
        with urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:  # nosec B310
            data = json.loads(response.read().decode("utf-8"))
        ordered = sorted(data["data"], key=lambda item: item.get("index", 0))
        vectors = [[float(value) for value in item["embedding"]] for item in ordered]
        if len(vectors) != len(texts):
            raise ValueError(f"embedding count mismatch: {len(vectors)} != {len(texts)}")
        self._cache_write(texts, vectors)
        return vectors

    def _embed_openrouter(self, text: str) -> list[float]:
        cached = self._cache_read([text])
        if cached is not None:
            return cached[0]
        payload = json.dumps({"model": self.settings.embedding_model, "input": text}).encode("utf-8")
        request = Request(
            f"{self.settings.openrouter_base_url.rstrip('/')}/embeddings",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.settings.openrouter_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": str(self.settings.repo_root),
                "X-Title": "Message Notification Router",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:  # nosec B310 - trusted OpenRouter endpoint
            data = json.loads(response.read().decode("utf-8"))
        vector = data["data"][0]["embedding"]
        result = [float(value) for value in vector]
        self._cache_write([text], [result])
        return result

    def _cache_path(self, texts: list[str]) -> Path:
        digest = hashlib.sha256((self.settings.embedding_model + "\0" + "\0".join(texts)).encode()).hexdigest()
        return self.settings.repo_root / "code" / ".cache" / "embeddings" / f"{digest}.json"

    def _cache_read(self, texts: list[str]) -> list[list[float]] | None:
        path = self._cache_path(texts)
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, list) and len(value) == len(texts) else None
        except (OSError, ValueError):
            return None

    def _cache_write(self, texts: list[str], vectors: list[list[float]]) -> None:
        path = self._cache_path(texts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(vectors, separators=(",", ":")), encoding="utf-8")

    def _embed_fallback(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
