from __future__ import annotations

from dataclasses import dataclass
from typing import DefaultDict

from ..models import (
    BusinessSummary,
    GroupMembership,
    GroupSummary,
    MessageRecord,
    UserBusinessRelation,
    UserSummary,
)
from .loader import load_dataset_bundle, parse_datetime, parse_time_window, resolve_dataset_dir, time_in_window


@dataclass(slots=True)
class HistoricalMessage(MessageRecord):
    event_opened: int = 0
    event_replied: int = 0
    event_reaction_time_minutes: float | None = None
    event_notification_dismissed: int = 0
    event_muted_after_message: int = 0
    event_reported: int = 0
    tokens: set[str] = None


@dataclass(slots=True)
class DatasetIndex:
    messages: list[MessageRecord]
    users: dict[str, UserSummary]
    groups: dict[str, GroupSummary]
    businesses: dict[str, BusinessSummary]
    group_members: dict[tuple[str, str], GroupMembership]
    user_business: dict[tuple[str, str], UserBusinessRelation]
    history: list[HistoricalMessage]
    history_by_user: DefaultDict[str, list[HistoricalMessage]]
    history_by_group: DefaultDict[str, list[HistoricalMessage]]
    history_by_business: DefaultDict[str, list[HistoricalMessage]]
    history_by_sender: DefaultDict[str, list[HistoricalMessage]]
    history_by_message_id: dict[str, HistoricalMessage]
    events_by_message_id: dict[str, dict[str, str]]
    daily_summary_by_user: dict[str, dict[str, int]]
    images: dict[str, str]
    voice_notes: dict[str, str]
    tables: dict[str, object] | None = None


# Imported after the dataclasses: joins.py needs DatasetIndex and
# HistoricalMessage while constructing the index.
from .joins import build_dataset_index


__all__ = [
    "BusinessSummary",
    "DatasetIndex",
    "GroupMembership",
    "GroupSummary",
    "HistoricalMessage",
    "MessageRecord",
    "UserBusinessRelation",
    "UserSummary",
    "build_dataset_index",
    "load_dataset_bundle",
    "parse_datetime",
    "parse_time_window",
    "resolve_dataset_dir",
    "time_in_window",
]
