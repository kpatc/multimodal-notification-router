from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline
from ..text import ContentSignals


class RiskExpert:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def score(self, message: MessageRecord, content: ContentSignals) -> float:
        sender_trust = self.pipeline._sender_trust(message, content)
        return self.pipeline._risk_score(message, content, sender_trust)
