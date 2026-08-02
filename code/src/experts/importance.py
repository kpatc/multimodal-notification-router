from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline
from ..text import ContentSignals


class ImportanceExpert:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def score(self, message: MessageRecord, content: ContentSignals, sender_trust: float, relationship: float) -> float:
        profile = self.pipeline._build_profile(message)
        return self.pipeline._importance_score(message, content, sender_trust, relationship, profile)
