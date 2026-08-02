from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Evidence:
    message_id: str
    score: float = 0.0
    source: str = "history"
    reason: str = ""
