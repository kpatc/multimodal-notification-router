from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


@dataclass(slots=True)
class Settings:
    repo_root: Path
    dataset_dir: Path
    output_path: Path
    openrouter_api_key: str | None
    openrouter_base_url: str
    embedding_model: str
    reasoning_model: str
    vision_model: str
    audio_model: str
    top_k_history: int
    hybrid_bm25_weight: float
    hybrid_embedding_weight: float
    llm_temperature: float
    llm_timeout_seconds: int

    @classmethod
    def load(cls, base_dir: Path | None = None) -> "Settings":
        repo_root = base_dir or Path(__file__).resolve().parents[4]
        _load_dotenv(repo_root / ".env")
        return cls(
            repo_root=repo_root,
            dataset_dir=repo_root / "dataset",
            output_path=repo_root / "dataset" / "output.csv",
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_KEY"),
            openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            embedding_model=os.getenv("OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small"),
            reasoning_model=os.getenv("OPENROUTER_REASONING_MODEL", "openai/gpt-4o-mini"),
            vision_model=os.getenv("OPENROUTER_VISION_MODEL", "google/gemini-2.5-flash-lite"),
            audio_model=os.getenv("OPENROUTER_AUDIO_MODEL", "google/gemini-2.5-flash-lite"),
            top_k_history=int(os.getenv("ROUTER_TOP_K_HISTORY", "1")),
            hybrid_bm25_weight=float(os.getenv("ROUTER_BM25_WEIGHT", "0.55")),
            hybrid_embedding_weight=float(os.getenv("ROUTER_EMBED_WEIGHT", "0.45")),
            llm_temperature=float(os.getenv("ROUTER_LLM_TEMPERATURE", "0.1")),
            llm_timeout_seconds=int(os.getenv("ROUTER_LLM_TIMEOUT_SECONDS", "60")),
        )

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key) and os.getenv("ROUTER_USE_LLM", "1").lower() not in {"0", "false", "no"}
