from __future__ import annotations

from ..data import MessageRecord
from ..core import RouterPipeline


class FatigueExpert:
    def __init__(self, pipeline: RouterPipeline) -> None:
        self.pipeline = pipeline

    def score(self, message: MessageRecord) -> float:
        profile = self.pipeline._build_profile(message)
        return self.pipeline._fatigue_score(profile)
