from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline
from ..text import ContentSignals


class UrgencyExpert:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def score(self, message: MessageRecord, content: ContentSignals) -> float:
        profile = self.pipeline._build_profile(message)
        return self.pipeline._urgency_score(message, content, profile)
