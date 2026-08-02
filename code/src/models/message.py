from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class MessageContext:
    message_id: str
    user_id: str
    conversation_type: str
    group_id: str
    business_id: str
    sender_user_id: str
    created_at: datetime | None
    message_text: str
    media_type: str
    media_id: str
    forwarded_count: int


MessageRecord = MessageContext
