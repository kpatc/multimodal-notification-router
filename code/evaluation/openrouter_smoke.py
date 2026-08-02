from __future__ import annotations

import os
from pathlib import Path
import sys
from time import perf_counter


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "code"))
os.environ["ROUTER_USE_LLM"] = "1"

from src.config import Settings
from src.retrieval.embeddings import EmbeddingService


def main() -> None:
    settings = Settings.load(REPO_ROOT)
    if not settings.openrouter_api_key:
        raise SystemExit("OpenRouter key is not configured")
    started = perf_counter()
    vector = EmbeddingService(settings)._embed_openrouter("notification routing smoke test")
    elapsed = perf_counter() - started
    print(f"embedding_ok model={settings.embedding_model} dimensions={len(vector)} elapsed={elapsed:.2f}s")
    service = EmbeddingService(settings)
    batch = service.embed_texts([f"historical notification {index}" for index in range(40)])
    query = service.embed_text("historical notification query")
    assert service.remote_available and len(batch) == 40
    assert len({len(item) for item in batch} | {len(query)}) == 1
    print(f"batch_ok count={len(batch)} dimensions={len(query)}")


if __name__ == "__main__":
    main()
