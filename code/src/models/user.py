from __future__ import annotations

from dataclasses import dataclass
from datetime import time


@dataclass(slots=True)
class UserProfile:
    user_id: str
    notification_tolerance: float
    fatigue: float
    dnd: bool
    reply_rate: float
    dismiss_rate: float
    preferred_businesses: tuple[str, ...] = ()
    muted_groups: tuple[str, ...] = ()


@dataclass(slots=True)
class BusinessProfile:
    business_id: str
    display_name: str
    brand_name: str
    category: str
    verified: int
    official_domain: str
    domain_used_by_sender: str
    account_age_days: int
    messages_sent_30d: int
    user_reports_30d: int
    domain_used_by_sender_age_days: int


@dataclass(slots=True)
class GroupProfile:
    group_id: str
    group_name: str
    group_type: str
    member_count: int
    admin_count: int
    created_at: str
    messages_30d: int


@dataclass(slots=True)
class UserRecord:
    user_id: str
    do_not_disturb_window: str
    messages_opened_30d: int
    messages_replied_30d: int
    notifications_dismissed_30d: int
    messages_reported_30d: int
    dnd_start: time | None = None
    dnd_end: time | None = None
    notif_sent_14d: int = 0
    notif_dismissed_14d: int = 0


@dataclass(slots=True)
class GroupMembership:
    group_id: str
    user_id: str
    role: str
    joined_at: str
    messages_sent_30d: int
    messages_read_30d: int
    replies_sent_30d: int
    notifications_dismissed_30d: int
    group_muted_by_user: int


@dataclass(slots=True)
class UserBusinessRelation:
    user_id: str
    business_id: str
    why_user_knows_account: str
    last_activity_at: str
    allows_promotions: int
    promotions_opted_out_at: str
    activity_count_180d: int
    messages_opened_30d: int
    messages_dismissed_30d: int
    messages_replied_30d: int
    last_reply_at: str


UserSummary = UserRecord
BusinessSummary = BusinessProfile
GroupSummary = GroupProfile
