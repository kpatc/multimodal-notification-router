from __future__ import annotations

from dataclasses import dataclass

from ..models import DecisionResult, Evidence, MessageRecord, BusinessProfile, GroupProfile, UserProfile
from ..core import RouterPipeline
from ..llm.router import OpenRouterDecisionRouter


@dataclass(slots=True)
class ScoreBundle:
    urgency: float
    importance: float
    trust: float
    preference: float
    risk: float
    fatigue: float


class DecisionEngine:
    def __init__(self, kernel: RouterPipeline, llm_router: OpenRouterDecisionRouter | None = None) -> None:
        self.kernel = kernel
        self.llm_router = llm_router

    def decide(
        self,
        message: MessageRecord,
        content,
        sender_trust: float,
        urgency: float,
        importance: float,
        preference: float,
        risk: float,
        fatigue: float,
        evidence: list[Evidence],
        user_profile: UserProfile | None = None,
        group_profile: GroupProfile | None = None,
        business_profile: BusinessProfile | None = None,
    ) -> DecisionResult:
        action, message_type = self.kernel._decide(message, content, sender_trust, urgency, importance, preference, risk, fatigue)
        reason = self.kernel._build_reason(message, content, action, message_type, [item.message_id for item in evidence])
        confidence = self.kernel._confidence(action, message_type, sender_trust, urgency, importance, preference, risk, fatigue, len(evidence))

        llm_result = None
        hard_safety_rule = risk >= 0.70 or (content.has_code and (content.has_url or "otp" in content.raw_text.lower()))
        if self.llm_router is not None and not hard_safety_rule:
            llm_result = self.llm_router.route(
                message=message,
                user_profile=user_profile,
                group_profile=group_profile,
                business_profile=business_profile,
                evidence=evidence,
                scores={
                    "rule_action": action,
                    "rule_message_type": message_type,
                    "urgency": urgency,
                    "importance": importance,
                    "trust": sender_trust,
                    "preference": preference,
                    "risk": risk,
                    "fatigue": fatigue,
                },
            )

        valid_types = {"personal", "urgent", "event", "payment", "business_update", "promotion", "greeting", "forward", "spam", "scam", "unknown"}
        if (llm_result is not None and llm_result.action in {"notify", "digest", "mute"}
                and llm_result.message_type in valid_types):
            agrees = llm_result.action == action and llm_result.message_type == message_type
            high_conviction_override = confidence < 0.64 and llm_result.confidence >= 0.85
            if not agrees and not high_conviction_override:
                return DecisionResult(
                    action=action, message_type=message_type, reason=reason,
                    confidence=confidence, evidence_message_ids=tuple(item.message_id for item in evidence),
                    source="rules_guardrail",
                )
            return DecisionResult(
                action=llm_result.action,
                message_type=llm_result.message_type,
                reason=llm_result.reason or reason,
                confidence=round(min(0.98, 0.45 * confidence + 0.55 * llm_result.confidence), 2),
                evidence_message_ids=tuple(item.message_id for item in evidence) or llm_result.evidence_message_ids,
                source=llm_result.source,
            )

        return DecisionResult(
            action=action,
            message_type=message_type,
            reason=reason,
            confidence=confidence,
            evidence_message_ids=tuple(item.message_id for item in evidence),
            source="rules",
        )
