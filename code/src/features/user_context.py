from __future__ import annotations

from dataclasses import dataclass

from ..data import DatasetIndex, UserSummary


@dataclass(slots=True)
class UserProfile:
    notification_tolerance: float
    fatigue: float
    dnd: bool
    reply_rate: float
    dismiss_rate: float
    preferred_businesses: tuple[str, ...]
    muted_groups: tuple[str, ...]


class UserContextBuilder:
    def build(
        self,
        user: UserSummary | None,
        *,
        user_id: str | None = None,
        dataset: DatasetIndex | None = None,
    ) -> UserProfile:
        if user is None:
            return UserProfile(0.5, 0.4, False, 0.3, 0.3, (), ())

        total = max(1, user.messages_opened_30d + user.notifications_dismissed_30d)
        preferred_businesses = self._preferred_businesses(user_id, dataset)
        muted_groups = self._muted_groups(user_id, dataset)
        return UserProfile(
            notification_tolerance=0.35 + 0.30 * (user.messages_opened_30d / total),
            fatigue=0.25 + 0.35 * (user.notifications_dismissed_30d / total),
            dnd=bool(user.dnd_start and user.dnd_end),
            reply_rate=user.messages_replied_30d / max(1, user.messages_opened_30d),
            dismiss_rate=user.notifications_dismissed_30d / total,
            preferred_businesses=preferred_businesses,
            muted_groups=muted_groups,
        )

    def _preferred_businesses(self, user_id: str | None, dataset: DatasetIndex | None) -> tuple[str, ...]:
        if not user_id or dataset is None:
            return ()

        scored: list[tuple[float, str]] = []
        for (relation_user_id, business_id), relation in dataset.user_business.items():
            if relation_user_id != user_id:
                continue
            if relation.promotions_opted_out_at:
                continue
            business = dataset.businesses.get(business_id)
            if business is None:
                continue

            score = 0.0
            score += 0.08 * relation.activity_count_180d
            score += 0.12 * relation.messages_opened_30d
            score += 0.18 * relation.messages_replied_30d
            score += 0.06 * relation.messages_dismissed_30d
            score += 0.12 if relation.allows_promotions else 0.0
            score += 0.10 if business.verified else 0.0
            if business.category in {"bank", "payments", "travel", "ride_booking", "food_delivery", "utilities", "healthcare"}:
                score += 0.12
            scored.append((score, business_id))

        scored.sort(reverse=True)
        return tuple(business_id for _, business_id in scored[:5])

    def _muted_groups(self, user_id: str | None, dataset: DatasetIndex | None) -> tuple[str, ...]:
        if not user_id or dataset is None:
            return ()

        scored: list[tuple[float, str]] = []
        for (group_id, member_user_id), membership in dataset.group_members.items():
            if member_user_id != user_id:
                continue
            group = dataset.groups.get(group_id)
            if group is None:
                continue

            score = 0.0
            score += 0.20 if membership.group_muted_by_user else 0.0
            score += 0.08 * membership.notifications_dismissed_30d
            score -= 0.08 * membership.replies_sent_30d
            score -= 0.05 * membership.messages_read_30d
            if group.group_type in {"broadcast", "marketplace", "promotions", "investment_tips"}:
                score += 0.12
            if score > 0.20:
                scored.append((score, group_id))

        scored.sort(reverse=True)
        return tuple(group_id for _, group_id in scored[:5])
