from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline
from ..text import ContentSignals


class PreferenceExpert:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def score(self, message: MessageRecord, content: ContentSignals) -> float:
        return self.pipeline._preference_score(message, content)
