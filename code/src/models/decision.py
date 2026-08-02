from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class DecisionResult:
    action: str
    message_type: str
    reason: str
    confidence: float
    evidence_message_ids: tuple[str, ...] = ()
    source: str = "rules"
