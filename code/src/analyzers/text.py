from __future__ import annotations

from dataclasses import dataclass

from ..data import HistoricalMessage, MessageRecord
from ..text import ContentSignals, analyze_content
from ..retrieval.embeddings import EmbeddingService


@dataclass(slots=True)
class TextAnalysis:
    signals: ContentSignals
    clean_text: str
    embeddings: list[float] | None
    category: str


class TextAnalyzer:
    def __init__(self, embedding_service: EmbeddingService | None = None) -> None:
        self.embedding_service = embedding_service

    def analyze(self, text: str, media_type: str = "", forwarded_count: int = 0) -> TextAnalysis:
        signals = analyze_content(text, media_type, forwarded_count)
        embedding = self.embedding_service.embed_text(text) if self.embedding_service else None
        return TextAnalysis(signals=signals, clean_text=text.strip(), embeddings=embedding, category=signals.message_type_hint)

    def analyze_message(self, message: MessageRecord, history: HistoricalMessage | None = None) -> TextAnalysis:
        text = message.message_text or ""
        if not text and history is not None:
            text = history.message_text
        if not text:
            if message.media_type == "image":
                text = "OCR image attachment with poster, screenshot, QR, payment or date cues."
            elif message.media_type == "voice":
                text = "ASR voice note with request, urgency, payment or schedule cues."
        return self.analyze(text, message.media_type, message.forwarded_count)
