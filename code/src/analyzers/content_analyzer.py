from __future__ import annotations

from ..data import DatasetIndex, MessageRecord
from ..text import ContentSignals, analyze_content


class ContentAnalyzer:
    def analyze(self, text: str, media_type: str = "", forwarded_count: int = 0) -> ContentSignals:
        return analyze_content(text, media_type, forwarded_count)

    def analyze_message(self, message: MessageRecord, dataset: DatasetIndex | None = None) -> ContentSignals:
        text = (message.message_text or "").strip()
        if not text:
            text = self._media_fallback_text(message, dataset)
        return analyze_content(text, message.media_type, message.forwarded_count)

    def _media_fallback_text(self, message: MessageRecord, dataset: DatasetIndex | None) -> str:
        if message.media_type == "image":
            if message.business_id:
                return "OCR image screenshot with payment request, date, phone number, or business update cues."
            if message.group_id:
                return "OCR image poster or screenshot with dates, QR code, or shared announcement cues."
            return "OCR image attachment with visual details, screenshot text, or phone number cues."
        if message.media_type == "voice":
            if message.business_id:
                return "ASR voice note with business update, payment, or urgent delivery cues."
            if message.group_id:
                return "ASR voice note with group update, meeting, or schedule cues."
            return "ASR voice note with personal request, deadline, or urgent cues."
        if dataset and message.media_id:
            if message.media_id in dataset.images:
                return "OCR attachment screenshot or poster."
            if message.media_id in dataset.voice_notes:
                return "ASR attachment voice note."
        return "Attachment with additional context."
