from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .data import (
    BusinessSummary,
    DatasetIndex,
    GroupMembership,
    GroupSummary,
    HistoricalMessage,
    MessageRecord,
    UserBusinessRelation,
    build_dataset_index,
    resolve_dataset_dir,
    time_in_window,
)
from .analyzers.content_analyzer import ContentAnalyzer
from .features.user_context import UserContextBuilder
from .text import ContentSignals, clip01, jaccard


ALLOWED_MESSAGE_TYPES = {
    "personal", "urgent", "event", "payment", "business_update", "promotion", "greeting", "forward", "spam", "scam", "unknown",
}


@dataclass(slots=True)
class ProfileScores:
    notification_tolerance: float
    fatigue: float
    reply_rate: float
    dismiss_rate: float
    report_rate: float
    recent_notification_load: float
    dnd_active: bool
    preferred_businesses: tuple[str, ...]
    muted_groups: tuple[str, ...]


@dataclass(slots=True)
class RetrievalHit:
    message_id: str
    score: float
    record: HistoricalMessage


class RouterPipeline:
    def __init__(self, index: DatasetIndex):
        self.index = index
        self.content_analyzer = ContentAnalyzer()
        from .analyzers.sender_analyzer import SenderAnalyzer
        from .decision.engine import DecisionEngine
        from .explanation.generator import ExplanationGenerator
        from .experts.fatigue import FatigueExpert
        from .experts.importance import ImportanceExpert
        from .experts.preference import PreferenceExpert
        from .experts.risk import RiskExpert
        from .experts.trust import TrustExpert
        from .experts.urgency import UrgencyExpert
        from .retrieval.historical_retriever import HistoricalRetriever

        self.sender_analyzer = SenderAnalyzer(self)
        self.urgency_expert = UrgencyExpert(self)
        self.importance_expert = ImportanceExpert(self)
        self.trust_expert = TrustExpert(self)
        self.preference_expert = PreferenceExpert(self)
        self.risk_expert = RiskExpert(self)
        self.fatigue_expert = FatigueExpert(self)
        self.historical_retriever = HistoricalRetriever(self)
        self.decision_engine = DecisionEngine(self)
        self.explanation_generator = ExplanationGenerator(self)
        self.user_context_builder = UserContextBuilder()

    @classmethod
    def from_dataset(cls, base_dir: Path | None = None) -> "RouterPipeline":
        return cls(build_dataset_index(base_dir))

    def predict_all(self) -> list[dict[str, str]]:
        return [self.predict_one(message) for message in self.index.messages]

    def predict_one(self, message: MessageRecord) -> dict[str, str]:
        content = self.content_analyzer.analyze_message(message, self.index)
        sender_trust = self.sender_analyzer.score(message, content)
        sender_trust = clip01((sender_trust + self.trust_expert.score(message, content)) / 2.0)
        relationship = self._relationship_strength(message)
        urgency = self.urgency_expert.score(message, content)
        importance = self.importance_expert.score(message, content, sender_trust, relationship)
        preference = self.preference_expert.score(message, content)
        risk = self.risk_expert.score(message, content)
        fatigue = self.fatigue_expert.score(message)

        preliminary_action, preliminary_type = self._decide(message, content, sender_trust, urgency, importance, preference, risk, fatigue)
        evidence_ids = self.historical_retriever.top_k(message, content, preliminary_action, preliminary_type)
        from .models import Evidence
        evidence = [Evidence(message_id=item) for item in evidence_ids]
        decision = self.decision_engine.decide(
            message, content, sender_trust, urgency, importance, preference, risk,
            fatigue, evidence,
        )
        action, message_type = decision.action, decision.message_type
        reason = self.explanation_generator.generate(message, content, decision, evidence)
        confidence = self._confidence(action, message_type, sender_trust, urgency, importance, preference, risk, fatigue, len(evidence_ids))

        return {
            "message_id": message.message_id,
            "action": action,
            "message_type": message_type,
            "reason": reason,
            "confidence": f"{confidence:.2f}",
            "evidence_message_ids": ";".join(evidence_ids) if evidence_ids else "none",
        }

    def _build_profile(self, message: MessageRecord) -> ProfileScores:
        user = self.index.users.get(message.user_id)
        if not user:
            return ProfileScores(0.5, 0.4, 0.3, 0.3, 0.05, 0.0, False, (), ())

        user_context = self.user_context_builder.build(user, user_id=message.user_id, dataset=self.index)

        total_user_feedback = user.messages_opened_30d + user.notifications_dismissed_30d + user.messages_reported_30d
        reply_rate = user.messages_replied_30d / max(1, user.messages_opened_30d)
        dismiss_rate = user.notifications_dismissed_30d / max(1, user.messages_opened_30d + user.notifications_dismissed_30d)
        report_rate = user.messages_reported_30d / max(1, total_user_feedback)
        sent = user.notif_sent_14d
        dismissed = user.notif_dismissed_14d
        recent_load = sent / max(1, user.notif_sent_14d + 1)
        fatigue = clip01(0.25 + 0.40 * dismiss_rate + 0.15 * report_rate + 0.20 * min(1.0, sent / 60.0) + 0.10 * min(1.0, dismissed / 25.0))
        dnd_active = bool(message.created_at and user.dnd_start and user.dnd_end and time_in_window(message.created_at.time(), user.dnd_start, user.dnd_end))
        notification_tolerance = clip01(user_context.notification_tolerance + 0.05 * reply_rate - 0.05 * dismiss_rate)
        fatigue = clip01(max(fatigue, user_context.fatigue))
        return ProfileScores(
            notification_tolerance,
            fatigue,
            reply_rate,
            dismiss_rate,
            report_rate,
            recent_load,
            dnd_active,
            user_context.preferred_businesses,
            user_context.muted_groups,
        )

    def _group_membership(self, message: MessageRecord) -> GroupMembership | None:
        return self.index.group_members.get((message.group_id, message.user_id)) if message.group_id else None

    def _business_relation(self, message: MessageRecord) -> UserBusinessRelation | None:
        return self.index.user_business.get((message.user_id, message.business_id)) if message.business_id else None

    def _group_summary(self, message: MessageRecord) -> GroupSummary | None:
        return self.index.groups.get(message.group_id) if message.group_id else None

    def _business_summary(self, message: MessageRecord) -> BusinessSummary | None:
        return self.index.businesses.get(message.business_id) if message.business_id else None

    def _sender_trust(self, message: MessageRecord, content: ContentSignals) -> float:
        trust = 0.5
        group = self._group_summary(message)
        business = self._business_summary(message)
        membership = self._group_membership(message)
        relation = self._business_relation(message)

        if business:
            trust = 0.55 + 0.18 * business.verified
            if business.official_domain and business.domain_used_by_sender and business.official_domain == business.domain_used_by_sender:
                trust += 0.10
            elif business.official_domain and business.domain_used_by_sender and business.official_domain != business.domain_used_by_sender:
                trust -= 0.22
            trust -= min(0.22, business.user_reports_30d / 50.0)
            trust -= min(0.14, max(0, business.account_age_days < 45) * 0.14)
            if relation:
                trust += 0.10 if relation.activity_count_180d > 3 else 0.04
                if relation.promotions_opted_out_at:
                    trust -= 0.08
        elif group:
            trust = 0.50
            group_type = group.group_type.lower()
            if group_type in {"family", "extended_family", "friends", "college_students", "alumni"}:
                trust += 0.10
            elif group_type in {"society", "school_group", "coworker", "college_faculty", "caregiving"}:
                trust += 0.08
            elif group_type in {"marketplace", "real_estate", "investment_tips", "finance_help"}:
                trust -= 0.05
            if membership:
                if membership.role == "admin":
                    trust += 0.10
                if membership.group_muted_by_user:
                    trust -= 0.18
        else:
            trust = 0.45
            if message.sender_user_id:
                prior = self.index.history_by_sender.get(message.sender_user_id, [])
                if prior:
                    replies = sum(item.event_replied for item in prior[:10])
                    opens = sum(item.event_opened for item in prior[:10])
                    trust += 0.10 if replies > 0 else 0.0
                    trust += 0.05 if opens > 1 else 0.0

        trust -= 0.20 if content.risk_score >= 0.60 else 0.0
        return clip01(trust)

    def _relationship_strength(self, message: MessageRecord) -> float:
        score = 0.15
        relation = self._business_relation(message)
        membership = self._group_membership(message)
        if relation:
            score += min(0.40, relation.activity_count_180d / 20.0)
            score += 0.10 if relation.messages_replied_30d > 0 else 0.0
            score += 0.06 if relation.messages_opened_30d > 2 else 0.0
        if membership:
            score += min(0.30, membership.messages_read_30d / 30.0)
            score += min(0.15, membership.replies_sent_30d / 10.0)
        return clip01(score)

    def _urgency_score(self, message: MessageRecord, content: ContentSignals, profile: ProfileScores) -> float:
        score = content.urgency_score
        group = self._group_summary(message)
        business = self._business_summary(message)
        relation = self._business_relation(message)
        membership = self._group_membership(message)

        if message.created_at:
            hour = message.created_at.hour
            if profile.dnd_active and content.risk_score < 0.75:
                score -= 0.10
            if hour in {7, 8, 9, 12, 17, 18, 19, 20, 21}:
                score += 0.03

        if business:
            if business.category in {"bank", "payments", "ride_booking", "food_delivery", "travel", "logistics", "utilities"}:
                score += 0.14
            if relation and relation.last_activity_at:
                score += 0.07 if relation.activity_count_180d > 0 else 0.0
        if group:
            if group.group_type in {"society", "school_group", "coworker", "caregiving", "safety"}:
                score += 0.10
            if membership and membership.role == "admin":
                score += 0.06
        if content.has_time:
            score += 0.08
        if content.has_money:
            score += 0.07
        return clip01(score)

    def _importance_score(self, message: MessageRecord, content: ContentSignals, sender_trust: float, relationship: float, profile: ProfileScores) -> float:
        score = 0.12 + 0.22 * sender_trust + 0.18 * relationship
        group = self._group_summary(message)
        business = self._business_summary(message)
        membership = self._group_membership(message)
        relation = self._business_relation(message)

        if message.business_id and message.business_id in profile.preferred_businesses:
            score += 0.12
        if message.group_id and message.group_id in profile.muted_groups:
            score -= 0.15
        if content.message_type_hint in {"business_update", "payment", "event", "urgent", "personal"}:
            score += 0.10
        if business:
            if business.verified:
                score += 0.08
            if business.category in {"bank", "payments", "ride_booking", "food_delivery", "travel", "utilities", "healthcare", "ecommerce_delivery"}:
                score += 0.10
            if relation and relation.last_activity_at:
                score += 0.06
        if group:
            if group.group_type in {"family", "extended_family", "society", "school_group", "coworker", "caregiving", "safety"}:
                score += 0.12
            if membership:
                score += 0.08 if membership.role == "admin" else 0.03
                score -= 0.15 if membership.group_muted_by_user else 0.0
        if content.direct_ask:
            score += 0.10
        if content.has_url and content.message_type_hint == "promotion":
            score -= 0.05
        return clip01(score)

    def _preference_score(self, message: MessageRecord, content: ContentSignals) -> float:
        score = 0.18
        user = self.index.users.get(message.user_id)
        if user:
            total_feedback = user.messages_opened_30d + user.notifications_dismissed_30d + user.messages_reported_30d
            if total_feedback:
                score += 0.20 * (user.messages_opened_30d / total_feedback)
                score -= 0.15 * (user.notifications_dismissed_30d / total_feedback)
                score -= 0.12 * (user.messages_reported_30d / total_feedback)
            score += 0.06 * user.messages_replied_30d / max(1, user.messages_opened_30d)
        if message.group_id:
            membership = self._group_membership(message)
            if membership:
                score += 0.06 * membership.messages_read_30d / max(1, membership.messages_sent_30d + membership.messages_read_30d)
                score += 0.05 * membership.replies_sent_30d / max(1, membership.messages_read_30d)
                score -= 0.12 if membership.group_muted_by_user else 0.0
        if message.business_id:
            relation = self._business_relation(message)
            if relation:
                total = relation.messages_opened_30d + relation.messages_dismissed_30d + relation.messages_replied_30d
                if total:
                    score += 0.10 * (relation.messages_opened_30d / total)
                    score -= 0.10 * (relation.messages_dismissed_30d / total)
                    score += 0.08 * (relation.messages_replied_30d / total)
                if relation.allows_promotions:
                    score += 0.05
                if relation.promotions_opted_out_at:
                    score -= 0.14
        if content.forward_score > 0.3:
            score -= 0.08
        return clip01(score)

    def _risk_score(self, message: MessageRecord, content: ContentSignals, sender_trust: float) -> float:
        risk = content.risk_score
        business = self._business_summary(message)
        group = self._group_summary(message)
        relation = self._business_relation(message)
        membership = self._group_membership(message)

        if business:
            if not business.verified:
                risk += 0.12
            if business.official_domain and business.domain_used_by_sender and business.official_domain != business.domain_used_by_sender:
                risk += 0.18
            if business.user_reports_30d > 15:
                risk += 0.08
        if relation and relation.promotions_opted_out_at:
            risk += 0.08
        if group and membership and membership.group_muted_by_user:
            risk += 0.06
        if content.forward_score > 0.35:
            risk += 0.08
        if content.has_code and content.has_url:
            risk += 0.10
        if content.media_only and message.media_type == "voice":
            risk += 0.03
        if sender_trust < 0.35:
            risk += 0.08
        return clip01(risk)

    def _fatigue_score(self, profile: ProfileScores) -> float:
        score = 0.20 + 0.30 * profile.fatigue + 0.18 * profile.dismiss_rate + 0.08 * profile.report_rate
        if profile.dnd_active:
            score += 0.16
        score += 0.06 * min(1.0, profile.recent_notification_load)
        return clip01(score)

    def _decide(
        self,
        message: MessageRecord,
        content: ContentSignals,
        sender_trust: float,
        urgency: float,
        importance: float,
        preference: float,
        risk: float,
        fatigue: float,
    ) -> tuple[str, str]:
        group = self._group_summary(message)
        business = self._business_summary(message)
        membership = self._group_membership(message)
        relation = self._business_relation(message)

        message_type = self._message_type(message, content)

        lower = content.raw_text.lower()
        asks_for_code = content.has_code and any(word in lower for word in ("reply", "share", "send", "verify", "confirm"))
        safety_advisory = any(phrase in lower for phrase in ("never ask for otp", "never share otp", "safety advisory"))
        hard_scam = risk >= 0.78 or (content.has_code and content.has_url and not safety_advisory) or (asks_for_code and not safety_advisory)
        hard_spam = content.forward_score >= 0.45 and content.risk_score >= 0.45
        if hard_scam:
            return "mute", "scam"
        if hard_spam and message_type in {"forward", "promotion"}:
            return "mute", "spam"

        # High precision personalization rules learned from the supplied
        # schemas and examples. Safety always wins over engagement.
        if message.conversation_type == "personal":
            known_sender = bool(message.sender_user_id and any(
                item.user_id == message.user_id for item in self.index.history_by_sender.get(message.sender_user_id, [])
            ))
            if any(phrase in lower for phrase in ("nothing urgent", "no rush", "don't call now", "do not call now")):
                return "digest", "personal" if known_sender else "unknown"
            if content.has_code and any(word in lower for word in ("reply", "share", "send", "verify", "access")):
                return "mute", "scam"
            if content.direct_ask and known_sender and urgency >= 0.32:
                return "notify", "urgent" if urgency >= 0.58 else "personal"
            return "digest", "personal" if known_sender else "unknown"

        if group:
            utility_group = group.group_type in {"society", "school_group", "coworker", "college_faculty", "caregiving", "safety"}
            if message.media_type == "voice" and any(phrase in lower for phrase in ("nothing urgent", "no urgency", "urgency: none")):
                return "digest", "personal"
            if message.media_type == "voice" and any(phrase in lower for phrase in ("call now", "unwell", "going to the clinic", "emergency")):
                return "notify", "urgent"
            if content.forward_score >= 0.42:
                return "mute", "greeting" if content.greeting_score else "forward"
            if message.media_type == "voice" and content.media_only:
                user_history = self.index.history_by_user.get(message.user_id, [])
                replies = sum(item.event_replied for item in user_history)
                return ("notify", "urgent") if replies / max(1, len(user_history)) >= 0.30 else ("digest", "personal")
            if utility_group and (content.has_time or content.direct_ask):
                emergency = any(word in lower for word in ("water", "tanker", "emergency", "alert", "incident", "outage", "cannot wait"))
                work_deadline = group.group_type == "coworker" and ("@u_" in lower or any(word in lower for word in ("deadline", "eod", "client", "review")))
                group_type = "urgent" if (emergency or work_deadline) and group.group_type != "school_group" else "event"
                should_notify = urgency >= 0.42 or group.group_type == "school_group"
                return "notify" if should_notify else "digest", group_type
            if message_type == "greeting":
                return "digest", "greeting"
            if group.group_type in {"marketplace", "real_estate", "investment_tips", "finance_help"} or message_type == "promotion" or any(word in lower for word in ("selling", "price", "offer")):
                negative = self._negative_history_ratio(message)
                return ("mute" if negative >= 0.50 else "digest"), "promotion"
            if content.direct_ask and (urgency >= 0.40 or "@u_" in lower):
                return "notify", "urgent" if urgency >= 0.62 else "personal"
            return "digest", "personal" if message_type in {"unknown", "urgent"} else message_type

        if business:
            if message.media_type == "voice" and self._negative_history_ratio(message) >= 0.40:
                return "mute", "spam"
            if message_type == "promotion":
                negative = self._negative_history_ratio(message)
                opted_out = bool(relation and relation.promotions_opted_out_at)
                return ("mute" if opted_out or negative >= 0.50 else "digest"), "promotion"
            if any(word in lower for word in ("feedback", "survey", "safety advisory", "never ask for otp")):
                return "digest", "business_update"

        if business:
            if business.verified and risk < 0.50 and urgency + importance + preference >= 1.15:
                return "notify", message_type
            if relation and relation.promotions_opted_out_at:
                return "mute", "promotion" if message_type == "promotion" else message_type
            if risk > 0.60:
                return "mute", message_type if message_type != "unknown" else "spam"
            if importance + preference - fatigue >= 0.95:
                return "notify", message_type
            if importance + urgency - fatigue >= 0.70:
                return "digest", message_type
            return "digest" if sender_trust >= 0.45 else "mute", message_type

        if group:
            if membership and membership.group_muted_by_user and urgency < 0.65 and risk < 0.55:
                return "digest", message_type
            if group.group_type in {"society", "school_group", "coworker", "caregiving", "safety"} and urgency + importance - fatigue >= 0.95:
                return "notify", message_type if message_type != "unknown" else "event"
            if risk >= 0.60:
                return "mute", "spam" if content.forward_score > 0.3 else "scam"
            if content.forward_score >= 0.35 and urgency < 0.55:
                return "mute", "forward"
            if importance + preference - fatigue >= 0.78:
                return "notify" if urgency >= 0.75 else "digest", message_type
            if importance + urgency - fatigue >= 0.58:
                return "digest", message_type
            return "mute", message_type if message_type != "unknown" else "spam"

        if message.conversation_type == "personal":
            if risk >= 0.60:
                return "mute", "scam" if content.has_code or content.has_url else "spam"
            if content.direct_ask and urgency + importance - fatigue >= 0.80:
                return "notify", message_type if message_type != "unknown" else "personal"
            if content.forward_score >= 0.35:
                return "mute", "forward"
            if urgency + preference - fatigue >= 0.75:
                return "notify", message_type
            if importance + preference - fatigue >= 0.60:
                return "digest", message_type
            return "digest" if sender_trust > 0.40 else "mute", message_type

        if risk >= 0.70:
            return "mute", message_type if message_type != "unknown" else "spam"
        if urgency + importance - fatigue >= 0.80:
            return "notify", message_type
        if importance + preference - fatigue >= 0.60:
            return "digest", message_type
        return "mute", message_type

    def _message_type(self, message: MessageRecord, content: ContentSignals) -> str:
        lower = content.raw_text.lower()
        safety_advisory = any(phrase in lower for phrase in ("never ask for otp", "never share otp", "safety advisory"))
        if (content.risk_score >= 0.78 or (content.has_code and content.has_url)) and not safety_advisory:
            return "scam"
        business = self._business_summary(message)
        group = self._group_summary(message)
        if business and any(phrase in lower for phrase in ("safety advisory", "never ask for otp", "scam awareness", "scammers")):
            return "business_update"
        if business and content.promo_score >= 0.12:
            return "promotion"
        if business and any(word in lower for word in ("order", "delivery", "shipment", "account status", "feedback")):
            return "business_update"
        if business and any(word in lower for word in ("appointment", "booking", "scheduled", "prescription")):
            return "event"
        if group and group.group_type in {"school_group", "society", "college_faculty"} and (content.has_time or content.event_score):
            return "event"
        if content.payment_score >= 0.30:
            return "payment"
        if content.promo_score >= 0.12 and any(word in lower for word in ("selling", "offer", "discount", "unsubscribe", "sale")):
            return "promotion"
        if content.business_score >= 0.32:
            return "business_update"
        if content.event_score >= 0.30:
            return "event"
        if content.forward_score >= 0.34:
            return "forward"
        if content.greeting_score >= 0.24 and not content.direct_ask:
            return "greeting"
        if content.urgency_score >= 0.30:
            return "urgent"
        if message.conversation_type == "personal":
            return "personal"
        return content.message_type_hint if content.message_type_hint in ALLOWED_MESSAGE_TYPES else "unknown"

    def _negative_history_ratio(self, message: MessageRecord) -> float:
        records = list(self.index.history_by_user.get(message.user_id, [])[:12])
        if message.sender_user_id:
            sender_records = [item for item in records if item.sender_user_id == message.sender_user_id]
            records = sender_records or records
        if message.business_id:
            business_records = [item for item in records if item.business_id == message.business_id]
            records = business_records or records
        negative = sum(bool(item.event_notification_dismissed or item.event_muted_after_message or item.event_reported) for item in records)
        return negative / max(1, len(records))

    def _retrieve_evidence(self, message: MessageRecord, content: ContentSignals, action: str, message_type: str) -> list[str]:
        candidates: list[RetrievalHit] = []
        seen: set[str] = set()

        def add_hits(records: Iterable[HistoricalMessage], source_weight: float) -> None:
            for record in records:
                if record.message_id in seen or record.message_id == message.message_id:
                    continue
                similarity = jaccard(content.tokens, record.tokens)
                if similarity == 0 and source_weight < 1.0:
                    continue
                event_score = 0.0
                if record.event_replied:
                    event_score += 0.20
                if record.event_opened:
                    event_score += 0.10
                if record.event_notification_dismissed or record.event_muted_after_message or record.event_reported:
                    event_score -= 0.15
                if action == "mute" and (record.event_notification_dismissed or record.event_muted_after_message or record.event_reported):
                    event_score += 0.18
                if action == "notify" and (record.event_replied or record.event_opened):
                    event_score += 0.18
                if message_type in {"scam", "spam", "forward"} and (record.event_reported or record.event_muted_after_message):
                    event_score += 0.20
                score = source_weight + 2.5 * similarity + event_score
                candidates.append(RetrievalHit(record.message_id, score, record))
                seen.add(record.message_id)

        if message.business_id:
            add_hits(self.index.history_by_business.get(message.business_id, [])[:18], 2.2)
        if message.group_id:
            add_hits(self.index.history_by_group.get(message.group_id, [])[:18], 2.0)
        if message.sender_user_id:
            add_hits(self.index.history_by_sender.get(message.sender_user_id, [])[:18], 1.8)
        add_hits(self.index.history_by_user.get(message.user_id, [])[:18], 1.5)

        for record in self.index.history:
            if record.message_id in seen:
                continue
            similarity = jaccard(content.tokens, record.tokens)
            if similarity < 0.18:
                continue
            event_score = 0.16 if record.event_replied or record.event_opened else 0.0
            if record.event_notification_dismissed or record.event_muted_after_message or record.event_reported:
                event_score -= 0.12
            candidates.append(RetrievalHit(record.message_id, 0.8 + 2.0 * similarity + event_score, record))
            seen.add(record.message_id)

        candidates.sort(key=lambda item: (item.score, item.record.created_at or datetime.min), reverse=True)
        return [item.message_id for item in candidates[:3]]

    def _build_reason(self, message: MessageRecord, content: ContentSignals, action: str, message_type: str, evidence_ids: list[str]) -> str:
        suffix = " Similar historical messages were found." if evidence_ids else ""
        if action == "mute":
            if message_type == "scam":
                return "Suspicious request pattern with high scam risk, so it should be muted now." + suffix
            if message_type == "spam":
                return "Low-value repetitive content with weak trust signals, so it should be muted." + suffix
            if message_type == "forward":
                return "Forwarded chain-like content with low urgency and weak usefulness, so it should be muted." + suffix
            if message_type == "promotion":
                return "Promotional message is not useful for this user and should be muted." + suffix
            return "The message has low relevance or too much risk for this user, so it should be muted." + suffix
        if action == "notify":
            if message_type == "payment":
                return "Trusted payment-related update is time-sensitive and should interrupt the user now." + suffix
            if message_type == "business_update":
                return "Trusted business update is tied to recent activity and needs immediate attention." + suffix
            if message_type == "event":
                return "Operational group update is time-sensitive and should be surfaced now." + suffix
            if message_type == "urgent":
                return "The message contains an urgent request with enough context to notify now." + suffix
            return "The sender and context are important enough to notify the user now." + suffix
        if message_type == "promotion":
            return "Useful but non-urgent promotional content can be shown later in a digest." + suffix
        if message_type == "forward":
            return "Forwarded content is not urgent enough for interruption, so it can wait in a digest." + suffix
        if message_type == "greeting":
            return "The message is a low-urgency greeting and can be shown later." + suffix
        return "The message is useful but not urgent enough to interrupt now." + suffix

    def _confidence(
        self,
        action: str,
        message_type: str,
        sender_trust: float,
        urgency: float,
        importance: float,
        preference: float,
        risk: float,
        fatigue: float,
        evidence_count: int,
    ) -> float:
        base = 0.52
        if action == "mute" and message_type in {"scam", "spam"}:
            base = 0.92
        elif action == "notify" and message_type in {"payment", "business_update", "event"}:
            base = 0.86
        elif action == "digest":
            base = 0.74
        else:
            base = 0.66

        signal_strength = 0.35 * max(urgency, importance, preference) + 0.20 * sender_trust + 0.20 * risk + 0.10 * evidence_count
        if action == "mute":
            signal_strength += 0.12 * risk
        else:
            signal_strength += 0.08 * (importance + preference)

        uncertainty = 0.10 * fatigue + 0.06 * (1 - sender_trust)
        confidence = base + 0.18 * signal_strength - uncertainty
        return round(clip01(confidence), 2)


def run_pipeline(base_dir: Path | None = None, output_path: Path | None = None) -> list[dict[str, str]]:
    pipeline = RouterPipeline.from_dataset(base_dir)
    predictions = pipeline.predict_all()
    dataset_dir = resolve_dataset_dir(base_dir)
    target_path = output_path or dataset_dir / "output.csv"

    with target_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["message_id", "action", "message_type", "reason", "confidence", "evidence_message_ids"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(predictions)

    return predictions
