from __future__ import annotations

from dataclasses import dataclass
import base64
import json
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen
import sys

from ..config import Settings
from ..data import DatasetIndex, MessageRecord
from .text import TextAnalysis, TextAnalyzer

try:
    import easyocr  # type: ignore
except Exception:  # pragma: no cover - optional dependency fallback
    easyocr = None


@dataclass(slots=True)
class ImageAnalysis(TextAnalysis):
    ocr_text: str = ""
    qr_detected: bool = False
    poster_detected: bool = False
    payment_detected: bool = False


class ImageAnalyzer:
    def __init__(self, text_analyzer: TextAnalyzer, index: DatasetIndex | None = None,
                 settings: Settings | None = None) -> None:
        self.text_analyzer = text_analyzer
        self.index = index
        self.settings = settings
        self.reader = None

    def analyze(self, message: MessageRecord) -> ImageAnalysis:
        media_text = self._ocr(message.media_id)
        combined = " ".join(part for part in (message.message_text, media_text) if part).strip()
        text_result = self.text_analyzer.analyze(combined, "image", message.forwarded_count)
        lower = combined.lower()
        return ImageAnalysis(
            text_result.signals, text_result.clean_text, text_result.embeddings,
            text_result.category, media_text,
            "qr" in lower or "scan" in lower, bool(lower.strip()),
            any(word in lower for word in ("pay", "payment", "rs", "refund", "wallet", "invoice")),
        )

    def _ocr(self, media_id: str) -> str:
        path = self._media_path(media_id)
        if path is None:
            return ""
        local_text = self._easyocr(path)
        if local_text:
            return local_text
        return self._openrouter_vision(path)

    def _media_path(self, media_id: str) -> Path | None:
        if not self.index or not self.settings or media_id not in self.index.images:
            return None
        path = self.settings.dataset_dir / self.index.images[media_id]
        return path if path.is_file() else None

    def _easyocr(self, path: Path) -> str:
        if easyocr is None:
            return ""
        try:
            if self.reader is None:
                self.reader = easyocr.Reader(["en"], gpu=False)
            return " ".join(str(item) for item in self.reader.readtext(str(path), detail=0))
        except Exception:
            return ""

    def _openrouter_vision(self, path: Path) -> str:
        if not self.settings or not self.settings.llm_enabled:
            return ""
        try:
            cache = self._cache_path(path)
            if cache.exists():
                return cache.read_text(encoding="utf-8")
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            payload = {"model": self.settings.vision_model, "messages": [{"role": "user", "content": [
                {"type": "text", "text": "Transcribe all visible text and briefly identify poster, QR, payment, urgency and scam cues."},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
            ]}], "temperature": 0}
            request = Request(f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
                data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {self.settings.openrouter_api_key}",
                "Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:  # nosec B310
                result = str(json.loads(response.read())["choices"][0]["message"]["content"])
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(result, encoding="utf-8")
            return result
        except Exception as exc:
            print(f"[openrouter] vision fallback for {path.name}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return ""

    def _cache_path(self, path: Path) -> Path:
        assert self.settings is not None
        digest = hashlib.sha256((self.settings.vision_model + ":").encode() + path.read_bytes()).hexdigest()
        return self.settings.repo_root / "code" / ".cache" / "vision" / f"{digest}.txt"
