from __future__ import annotations

from dataclasses import dataclass

from ..data import DatasetIndex


@dataclass(slots=True)
class GroupFeatures:
    group_id: str
    group_activity: float
    group_admin_ratio: float
    group_muted: bool
    group_read_rate: float
    group_reply_rate: float


def build_group_features(index: DatasetIndex, group_id: str, user_id: str | None = None) -> GroupFeatures:
    group = index.groups.get(group_id)
    if group is None:
        return GroupFeatures(group_id, 0.0, 0.0, False, 0.0, 0.0)

    members = [membership for (gid, _), membership in index.group_members.items() if gid == group_id]
    admin_ratio = group.admin_count / max(1, group.member_count)
    activity = min(1.0, group.messages_30d / max(1, group.member_count * 3))
    read_rate = sum(member.messages_read_30d for member in members) / max(1, sum(member.messages_sent_30d + member.messages_read_30d for member in members))
    reply_rate = sum(member.replies_sent_30d for member in members) / max(1, sum(member.messages_read_30d for member in members))
    muted = bool(user_id and any(member.user_id == user_id and member.group_muted_by_user for member in members))
    return GroupFeatures(group_id, activity, admin_ratio, muted, read_rate, reply_rate)
