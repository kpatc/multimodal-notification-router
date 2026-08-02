from __future__ import annotations

from ..core import RouterPipeline
from ..models import DecisionResult, Evidence, MessageRecord


class ExplanationGenerator:
    def __init__(self, kernel: RouterPipeline) -> None:
        self.kernel = kernel

    def generate(self, message: MessageRecord, content, decision: DecisionResult, evidence: list[Evidence]) -> str:
        if decision.reason:
            return decision.reason
        return self.kernel._build_reason(message, content, decision.action, decision.message_type, [item.message_id for item in evidence])
