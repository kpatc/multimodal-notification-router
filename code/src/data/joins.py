from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from ..models import (
    BusinessSummary,
    GroupMembership,
    GroupSummary,
    MessageRecord,
    UserBusinessRelation,
    UserSummary,
)
from ..text import tokenize
from .loader import DataBundle, load_dataset_bundle, parse_datetime, parse_time_window
from . import DatasetIndex, HistoricalMessage


def _to_int(value, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(value)
    except Exception:
        return default


def _to_float(value, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except Exception:
        return default


def _record(row, key: str):
    if hasattr(row, "to_dict"):
        return row.to_dict().get(key)
    return row.get(key, "")


def _iter_rows(frame):
    if hasattr(frame, "iterrows"):
        for _, row in frame.iterrows():
            yield row
    else:
        yield from frame


def _load_messages(messages_frame) -> list[MessageRecord]:
    messages: list[MessageRecord] = []
    for row in _iter_rows(messages_frame):
        created_at = _record(row, "created_at")
        if hasattr(created_at, "to_pydatetime"):
            created_at = created_at.to_pydatetime()
        elif isinstance(created_at, str):
            created_at = parse_datetime(created_at)
        messages.append(
            MessageRecord(
                message_id=_record(row, "message_id"),
                user_id=_record(row, "user_id"),
                conversation_type=_record(row, "conversation_type"),
                group_id=_record(row, "group_id") or "",
                business_id=_record(row, "business_id") or "",
                sender_user_id=_record(row, "sender_user_id") or "",
                created_at=created_at,
                message_text=_record(row, "message_text") or "",
                media_type=_record(row, "media_type") or "",
                media_id=_record(row, "media_id") or "",
                forwarded_count=_to_int(_record(row, "forwarded_count")),
            )
        )
    return messages


def _build_user_records(users_frame, daily_summary_frame) -> dict[str, UserSummary]:
    users: dict[str, UserSummary] = {}
    for row in _iter_rows(users_frame):
        user_id = _record(row, "user_id")
        users[user_id] = UserSummary(
            user_id=user_id,
            do_not_disturb_window=_record(row, "do_not_disturb_window") or "",
            messages_opened_30d=_to_int(_record(row, "messages_opened_30d")),
            messages_replied_30d=_to_int(_record(row, "messages_replied_30d")),
            notifications_dismissed_30d=_to_int(_record(row, "notifications_dismissed_30d")),
            messages_reported_30d=_to_int(_record(row, "messages_reported_30d")),
        )
        users[user_id].dnd_start, users[user_id].dnd_end = parse_time_window(users[user_id].do_not_disturb_window)

    for row in _iter_rows(daily_summary_frame):
        user = users.get(_record(row, "user_id"))
        if user is None:
            continue
        user.notif_sent_14d += _to_int(_record(row, "notifications_sent"))
        user.notif_dismissed_14d += _to_int(_record(row, "notifications_dismissed"))
    return users


def _build_groups(groups_frame) -> dict[str, GroupSummary]:
    groups: dict[str, GroupSummary] = {}
    for row in _iter_rows(groups_frame):
        group_id = _record(row, "group_id")
        groups[group_id] = GroupSummary(
            group_id=group_id,
            group_name=_record(row, "group_name") or "",
            group_type=_record(row, "group_type") or "",
            member_count=_to_int(_record(row, "member_count")),
            admin_count=_to_int(_record(row, "admin_count")),
            created_at=_record(row, "created_at") or "",
            messages_30d=_to_int(_record(row, "messages_30d")),
        )
    return groups


def _build_businesses(business_frame) -> dict[str, BusinessSummary]:
    businesses: dict[str, BusinessSummary] = {}
    for row in _iter_rows(business_frame):
        business_id = _record(row, "business_id")
        businesses[business_id] = BusinessSummary(
            business_id=business_id,
            display_name=_record(row, "display_name") or "",
            brand_name=_record(row, "brand_name") or "",
            category=_record(row, "category") or "",
            verified=_to_int(_record(row, "verified")),
            official_domain=_record(row, "official_domain") or "",
            domain_used_by_sender=_record(row, "domain_used_by_sender") or "",
            account_age_days=_to_int(_record(row, "account_age_days")),
            messages_sent_30d=_to_int(_record(row, "messages_sent_30d")),
            user_reports_30d=_to_int(_record(row, "user_reports_30d")),
            domain_used_by_sender_age_days=_to_int(_record(row, "domain_used_by_sender_age_days")),
        )
    return businesses


def _build_group_members(frame) -> dict[tuple[str, str], GroupMembership]:
    members: dict[tuple[str, str], GroupMembership] = {}
    for row in _iter_rows(frame):
        key = (_record(row, "group_id"), _record(row, "user_id"))
        members[key] = GroupMembership(
            group_id=_record(row, "group_id"),
            user_id=_record(row, "user_id"),
            role=_record(row, "role") or "",
            joined_at=_record(row, "joined_at") or "",
            messages_sent_30d=_to_int(_record(row, "messages_sent_30d")),
            messages_read_30d=_to_int(_record(row, "messages_read_30d")),
            replies_sent_30d=_to_int(_record(row, "replies_sent_30d")),
            notifications_dismissed_30d=_to_int(_record(row, "notifications_dismissed_30d")),
            group_muted_by_user=_to_int(_record(row, "group_muted_by_user")),
        )
    return members


def _build_user_business(frame) -> dict[tuple[str, str], UserBusinessRelation]:
    relations: dict[tuple[str, str], UserBusinessRelation] = {}
    for row in _iter_rows(frame):
        key = (_record(row, "user_id"), _record(row, "business_id"))
        relations[key] = UserBusinessRelation(
            user_id=_record(row, "user_id"),
            business_id=_record(row, "business_id"),
            why_user_knows_account=_record(row, "why_user_knows_account") or "",
            last_activity_at=_record(row, "last_activity_at") or "",
            allows_promotions=_to_int(_record(row, "allows_promotions")),
            promotions_opted_out_at=_record(row, "promotions_opted_out_at") or "",
            activity_count_180d=_to_int(_record(row, "activity_count_180d")),
            messages_opened_30d=_to_int(_record(row, "messages_opened_30d")),
            messages_dismissed_30d=_to_int(_record(row, "messages_dismissed_30d")),
            messages_replied_30d=_to_int(_record(row, "messages_replied_30d")),
            last_reply_at=_record(row, "last_reply_at") or "",
        )
    return relations


def _build_history(history_frame, events_frame) -> tuple[list[HistoricalMessage], dict[str, dict[str, str]]]:
    event_rows = { _record(row, "message_id"): row for row in _iter_rows(events_frame) }
    history: list[HistoricalMessage] = []
    for row in _iter_rows(history_frame):
        event = event_rows.get(_record(row, "message_id"), {})
        history.append(
            HistoricalMessage(
                message_id=_record(row, "message_id"),
                user_id=_record(row, "user_id"),
                conversation_type=_record(row, "conversation_type"),
                group_id=_record(row, "group_id") or "",
                business_id=_record(row, "business_id") or "",
                sender_user_id=_record(row, "sender_user_id") or "",
                created_at=parse_datetime(_record(row, "created_at")),
                message_text=_record(row, "message_text") or "",
                media_type=_record(row, "media_type") or "",
                media_id=_record(row, "media_id") or "",
                forwarded_count=_to_int(_record(row, "forwarded_count")),
                event_opened=_to_int(_record(event, "message_opened")),
                event_replied=_to_int(_record(event, "message_replied")),
                event_reaction_time_minutes=_to_float(_record(event, "reaction_time_minutes"), default=-1.0) if _record(event, "reaction_time_minutes") not in (None, "") else None,
                event_notification_dismissed=_to_int(_record(event, "notification_dismissed")),
                event_muted_after_message=_to_int(_record(event, "muted_after_message")),
                event_reported=_to_int(_record(event, "message_reported")),
                tokens=tokenize(_record(row, "message_text") or ""),
            )
        )
    return history, event_rows


def _build_daily_summary(frame) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = defaultdict(lambda: {"sent": 0, "dismissed": 0, "days": 0})
    for row in _iter_rows(frame):
        current = summary[_record(row, "user_id")]
        current["sent"] += _to_int(_record(row, "notifications_sent"))
        current["dismissed"] += _to_int(_record(row, "notifications_dismissed"))
        current["days"] += 1
    return summary


def build_dataset_index(base_dir: Path | None = None) -> DatasetIndex:
    bundle: DataBundle = load_dataset_bundle(base_dir)
    messages = _load_messages(bundle.messages)
    users = _build_user_records(bundle.users, bundle.daily_notification_summary)
    groups = _build_groups(bundle.groups)
    businesses = _build_businesses(bundle.business_accounts)
    group_members = _build_group_members(bundle.group_members)
    user_business = _build_user_business(bundle.user_business_history)
    history, events_by_message_id = _build_history(bundle.message_history, bundle.message_events)
    daily_summary_by_user = _build_daily_summary(bundle.daily_notification_summary)

    history_by_user: defaultdict[str, list[HistoricalMessage]] = defaultdict(list)
    history_by_group: defaultdict[str, list[HistoricalMessage]] = defaultdict(list)
    history_by_business: defaultdict[str, list[HistoricalMessage]] = defaultdict(list)
    history_by_sender: defaultdict[str, list[HistoricalMessage]] = defaultdict(list)
    history_by_message_id: dict[str, HistoricalMessage] = {}

    for record in sorted(history, key=lambda item: item.created_at or datetime.min, reverse=True):
        history_by_user[record.user_id].append(record)
        if record.group_id:
            history_by_group[record.group_id].append(record)
        if record.business_id:
            history_by_business[record.business_id].append(record)
        if record.sender_user_id:
            history_by_sender[record.sender_user_id].append(record)
        history_by_message_id[record.message_id] = record

    images = {str(_record(row, "image_id")): str(_record(row, "file_path")) for row in _iter_rows(bundle.images)}
    voice_notes = {str(_record(row, "voice_note_id")): str(_record(row, "file_path")) for row in _iter_rows(bundle.voice_notes)}

    tables = {}
    if hasattr(bundle.messages, "merge"):
        tables["messages"] = bundle.messages
        tables["users"] = bundle.users
        tables["groups"] = bundle.groups
        tables["business_accounts"] = bundle.business_accounts

    return DatasetIndex(
        messages=messages,
        users=users,
        groups=groups,
        businesses=businesses,
        group_members=group_members,
        user_business=user_business,
        history=history,
        history_by_user=history_by_user,
        history_by_group=history_by_group,
        history_by_business=history_by_business,
        history_by_sender=history_by_sender,
        history_by_message_id=history_by_message_id,
        events_by_message_id=events_by_message_id,
        daily_summary_by_user=daily_summary_by_user,
        images=images,
        voice_notes=voice_notes,
        tables=tables,
    )
