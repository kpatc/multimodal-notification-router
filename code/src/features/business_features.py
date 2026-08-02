from __future__ import annotations

from dataclasses import dataclass

from ..data import DatasetIndex


@dataclass(slots=True)
class BusinessFeatures:
    business_id: str
    business_trust: float
    recent_orders: float
    forward_score: float


def build_business_features(index: DatasetIndex, business_id: str, user_id: str | None = None) -> BusinessFeatures:
    business = index.businesses.get(business_id)
    if business is None:
        return BusinessFeatures(business_id, 0.0, 0.0, 0.0)

    relation = index.user_business.get((user_id, business_id)) if user_id else None
    trust = 0.55 + 0.18 * business.verified - min(0.25, business.user_reports_30d / 40.0)
    if business.official_domain and business.domain_used_by_sender and business.official_domain == business.domain_used_by_sender:
        trust += 0.08
    if business.official_domain and business.domain_used_by_sender and business.official_domain != business.domain_used_by_sender:
        trust -= 0.18
    if relation:
        trust += 0.10 if relation.activity_count_180d > 2 else 0.04
    return BusinessFeatures(business_id, max(0.0, min(1.0, trust)), float(business.messages_sent_30d), 0.0)
