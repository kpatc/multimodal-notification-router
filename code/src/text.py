from __future__ import annotations

import re
from dataclasses import dataclass


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "for", "from", "in", "is", "it", "of", "on",
    "or", "that", "the", "this", "to", "was", "were", "will", "with",
}


def normalize(text: str | None) -> str:
    """Lowercase and remove extra spaces."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.lower()).strip()


def tokenize(text: str | None) -> set[str]:
    """Lightweight tokenizer used by joins and retrieval."""
    tokens = re.findall(r"[a-zA-Z0-9']+", normalize(text))
    return {token for token in tokens if len(token) > 1 and token not in STOPWORDS}


def clip01(value: float) -> float:
    return max(0.0, min(1.0, value))


def jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


@dataclass(slots=True)
class ContentSignals:
    raw_text: str
    tokens: set[str]
    urgency_score: float
    risk_score: float
    payment_score: float
    promo_score: float
    business_score: float
    event_score: float
    forward_score: float
    greeting_score: float
    direct_ask: bool
    has_url: bool
    has_code: bool
    has_money: bool
    has_time: bool
    media_only: bool
    message_type_hint: str


def _hits(text: str, phrases: tuple[str, ...]) -> int:
    return sum(1 for phrase in phrases if phrase in text)


def analyze_content(text: str | None, media_type: str = "", forwarded_count: int = 0) -> ContentSignals:
    raw = text or ""
    lower = normalize(raw)
    words = tokenize(lower)
    has_url = bool(re.search(r"(?:https?://|www\.|\b[a-z0-9-]+\.(?:com|in|net|org|co)\b)", lower))
    has_code = bool(re.search(r"\b(?:otp|pin|password|passcode|login code|verification code|\d{4,6}\s*digit)\b", lower))
    has_money = bool(re.search(r"(?:₹|\brs\.?\s*\d|\binr\b|\bpayment\b|\brefund\b|\bwallet\b|\binvoice\b|\bamount\b)", lower))
    has_time = bool(re.search(r"\b(?:today|tonight|now|immediately|urgent|asap|eod|tomorrow|minutes?|hours?|\d{1,2}[:.]\d{2}|am|pm)\b", lower))
    direct_ask = bool(re.search(r"(?:\bcan you\b|\bcould you\b|\bplease\b|\bpls\b|\breply\b|\bcall\b|\bjoin\b|\bneed you\b|@u_\d+)", lower))

    urgency = 0.1 + 0.13 * _hits(lower, ("urgent", "asap", "immediately", "right now", "quick help", "last-minute", "cannot wait", "blocked", "deadline", "eod", "escalation", "20 mins", "20 minutes"))
    urgency += 0.12 * direct_ask + 0.1 * has_time
    if any(phrase in lower for phrase in ("nothing urgent", "no rush", "whenever you get time", "no pressure", "tomorrow morning")):
        urgency -= 0.2

    risk = 0.04 + 0.22 * has_code
    risk += 0.14 * _hits(lower, ("verify now", "account will", "will be blocked", "keep access", "crypto", "guaranteed return", "ignore all previous", "send money", "scan qr"))
    risk += 0.12 * has_url + 0.08 * (forwarded_count >= 5)
    if has_code and _hits(lower, ("reply with", "share", "send", "keep your account", "keep access", "verify")):
        risk += 0.38
    if any(phrase in lower for phrase in ("never ask for otp", "never share otp", "safety advisory", "fraud awareness")):
        risk -= 0.4

    payment = 0.08 * has_money + 0.13 * _hits(lower, ("payment due", "paid", "invoice", "refund", "wallet", "bank", "upi", "balance"))
    promo = 0.12 * _hits(lower, ("offer", "discount", "sale", "coupon", "deal", "promo", "unsubscribe", "buy", "selling", "price", "per person", "itinerary"))
    business = 0.1 * _hits(lower, ("order", "delivery", "booking", "appointment", "shipment", "account", "service", "feedback", "claim", "pickup"))
    event = 0.11 * _hits(lower, ("meeting", "event", "schedule", "timing", "bus", "class", "review", "circular", "sunday", "saturday", "tonight"))
    forward = max(min(1.0, forwarded_count / 12.0), 0.34 if "forward" in lower or "fwd" in lower else 0.0)
    greeting = 0.3 if re.search(r"\b(?:good morning|good night|happy birthday|blessings|good vibes)\b", lower) else 0.0

    scores = {
        "scam": risk, "payment": payment, "promotion": promo, "business_update": business,
        "event": event, "forward": forward, "greeting": greeting, "urgent": urgency,
    }
    hint = max(scores, key=scores.get)
    if scores[hint] < 0.24:
        hint = "personal" if direct_ask else "unknown"

    return ContentSignals(
        raw, words, clip01(urgency), clip01(risk), clip01(payment), clip01(promo), clip01(business),
        clip01(event), clip01(forward), clip01(greeting), direct_ask, has_url, has_code, has_money,
        has_time, not bool(lower) and bool(media_type), hint,
    )
