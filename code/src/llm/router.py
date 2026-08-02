from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import hashlib
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..config import Settings
from ..models import DecisionResult, Evidence, MessageRecord, UserProfile, BusinessProfile, GroupProfile
from .prompts import PromptManager


def _extract_json(text: str) -> dict[str, object]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


@dataclass(slots=True)
class OpenRouterDecisionRouter:
    settings: Settings
    prompts: PromptManager = field(default_factory=PromptManager)

    def route(
        self,
        message: MessageRecord,
        user_profile: UserProfile | None,
        group_profile: GroupProfile | None,
        business_profile: BusinessProfile | None,
        evidence: list[Evidence],
        scores: dict[str, float],
    ) -> DecisionResult | None:
        if not self.settings.llm_enabled:
            return None

        prompt = self.prompts.render(
            message_text=message.message_text,
            user_profile=user_profile,
            group_context=group_profile,
            business_context=business_profile,
            evidence=[asdict(e) for e in evidence],
            scores=scores,
        )
        try:
            payload = {
                "model": self.settings.reasoning_model,
                "messages": [
                    {"role": "system", "content": "You are a strict router returning valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": self.settings.llm_temperature,
                "max_tokens": 220,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "notification_decision",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "action": {"type": "string", "enum": ["notify", "digest", "mute"]},
                                "message_type": {"type": "string", "enum": ["personal", "urgent", "event", "payment", "business_update", "promotion", "greeting", "forward", "spam", "scam", "unknown"]},
                                "reason": {"type": "string"},
                                "confidence": {"type": "number", "minimum": 0, "maximum": 1}
                            },
                            "required": ["action", "message_type", "reason", "confidence"],
                            "additionalProperties": False
                        }
                    }
                },
            }
            cached = self._cache_read(payload)
            if cached is not None:
                parsed = cached
            else:
                parsed = self._request(payload)
                self._cache_write(payload, parsed)
            return DecisionResult(
                action=str(parsed.get("action", "digest")),
                message_type=str(parsed.get("message_type", "unknown")),
                reason=str(parsed.get("reason", "")),
                confidence=max(0.0, min(1.0, float(parsed.get("confidence", 0.75) or 0.75))),
                evidence_message_ids=tuple(e.message_id for e in evidence),
                source="openrouter",
            )
        except Exception as exc:
            print(f"[openrouter] decision fallback for {message.message_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return None

    def _request(self, payload: dict[str, object]) -> dict[str, object]:
        request = Request(
            f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.settings.openrouter_api_key}", "Content-Type": "application/json",
                     "HTTP-Referer": str(self.settings.repo_root), "X-Title": "Message Notification Router"}, method="POST")
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                with urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:  # nosec B310
                    response_data = json.loads(response.read().decode("utf-8"))
                return _extract_json(response_data["choices"][0]["message"]["content"])
            except HTTPError as exc:
                last_error = exc
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise
            except URLError as exc:
                last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"OpenRouter failed after retries: {last_error}")

    def _cache_path(self, payload: dict[str, object]) -> Path:
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        return self.settings.repo_root / "code" / ".cache" / "decisions" / f"{digest}.json"

    def _cache_read(self, payload: dict[str, object]) -> dict[str, object] | None:
        try:
            value = json.loads(self._cache_path(payload).read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else None
        except (OSError, ValueError):
            return None

    def _cache_write(self, payload: dict[str, object], parsed: dict[str, object]) -> None:
        path = self._cache_path(payload)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
