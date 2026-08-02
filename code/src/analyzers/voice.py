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


@dataclass(slots=True)
class VoiceAnalysis(TextAnalysis):
    transcription: str = ""
    language: str = "unknown"


try:
    from faster_whisper import WhisperModel  # type: ignore
except Exception:  # pragma: no cover
    WhisperModel = None


class VoiceAnalyzer:
    def __init__(self, text_analyzer: TextAnalyzer, index: DatasetIndex | None = None,
                 settings: Settings | None = None) -> None:
        self.text_analyzer = text_analyzer
        self.index = index
        self.settings = settings
        self.model = None

    def analyze(self, message: MessageRecord) -> VoiceAnalysis:
        transcription = message.message_text or self._transcribe(message.media_id)
        result = self.text_analyzer.analyze(transcription, "voice", message.forwarded_count)
        return VoiceAnalysis(result.signals, result.clean_text, result.embeddings,
                             result.category, transcription, "unknown")

    def _media_path(self, media_id: str) -> Path | None:
        if not self.index or not self.settings or media_id not in self.index.voice_notes:
            return None
        path = self.settings.dataset_dir / self.index.voice_notes[media_id]
        return path if path.is_file() else None

    def _transcribe(self, media_id: str) -> str:
        path = self._media_path(media_id)
        if path is None:
            return ""
        local = self._whisper(path)
        return local or self._openrouter_audio(path)

    def _whisper(self, path: Path) -> str:
        if WhisperModel is None:
            return ""
        try:
            if self.model is None:
                self.model = WhisperModel("small", device="cpu", compute_type="int8")
            segments, _ = self.model.transcribe(str(path), beam_size=3)
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception:
            return ""

    def _openrouter_audio(self, path: Path) -> str:
        if not self.settings or not self.settings.llm_enabled:
            return ""
        try:
            cache = self._cache_path(path)
            if cache.exists():
                return cache.read_text(encoding="utf-8")
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            payload = {"model": self.settings.audio_model, "messages": [{"role": "user", "content": [
                {"type": "text", "text": "Transcribe this voice note exactly, then summarize urgency, requests, payment and scam cues."},
                {"type": "input_audio", "input_audio": {"data": encoded, "format": "mp3"}},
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
            print(f"[openrouter] audio fallback for {path.name}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return ""

    def _cache_path(self, path: Path) -> Path:
        assert self.settings is not None
        digest = hashlib.sha256((self.settings.audio_model + ":").encode() + path.read_bytes()).hexdigest()
        return self.settings.repo_root / "code" / ".cache" / "audio" / f"{digest}.txt"
