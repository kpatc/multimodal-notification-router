from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline
from ..text import ContentSignals


class HistoricalRetriever:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def top_k(self, message: MessageRecord, content: ContentSignals, action: str, message_type: str) -> list[str]:
        return self.pipeline._retrieve_evidence(message, content, action, message_type)
