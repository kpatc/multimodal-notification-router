from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
import csv


BASE_DIR = Path(__file__).resolve().parents[3]
DATASET_DIR = BASE_DIR / "dataset"


REQUIRED_COLUMNS = {
    "messages.csv": {"message_id", "user_id", "conversation_type", "created_at", "message_text", "media_type", "media_id", "forwarded_count"},
    "users.csv": {"user_id", "messages_opened_30d", "messages_replied_30d", "notifications_dismissed_30d", "messages_reported_30d"},
    "groups.csv": {"group_id", "group_type", "member_count", "admin_count", "messages_30d"},
    "business_accounts.csv": {"business_id", "verified", "official_domain", "domain_used_by_sender", "account_age_days", "messages_sent_30d", "user_reports_30d"},
    "group_members.csv": {"group_id", "user_id", "role", "messages_sent_30d", "messages_read_30d", "replies_sent_30d", "notifications_dismissed_30d", "group_muted_by_user"},
    "user_business_history.csv": {"user_id", "business_id", "allows_promotions", "activity_count_180d", "messages_opened_30d", "messages_dismissed_30d", "messages_replied_30d"},
    "message_history.csv": {"message_id", "user_id", "conversation_type", "message_text", "media_type", "media_id", "forwarded_count"},
    "message_events.csv": {"user_id", "message_id", "message_opened", "message_replied", "notification_dismissed", "muted_after_message", "message_reported"},
    "daily_notification_summary.csv": {"user_id", "notifications_sent", "notifications_dismissed"},
    "images.csv": {"image_id", "file_path"},
    "voice_notes.csv": {"voice_note_id", "file_path"},
}


@dataclass(slots=True)
class DataBundle:
    messages: object
    users: object
    groups: object
    business_accounts: object
    group_members: object
    user_business_history: object
    message_history: object
    message_events: object
    daily_notification_summary: object
    images: object
    voice_notes: object


def resolve_dataset_dir(base_dir: Path | None = None) -> Path:
    if base_dir is None:
        return DATASET_DIR
    if (base_dir / "messages.csv").exists():
        return base_dir
    if (base_dir / "dataset").exists():
        return base_dir / "dataset"
    return base_dir


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def parse_time_window(window: str | None) -> tuple[time | None, time | None]:
    if not window or "-" not in window:
        return None, None
    start_text, end_text = window.split("-", 1)
    try:
        return datetime.strptime(start_text, "%H:%M").time(), datetime.strptime(end_text, "%H:%M").time()
    except ValueError:
        return None, None


def time_in_window(current: time, start: time | None, end: time | None) -> bool:
    if start is None or end is None:
        return False
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def _read_with_csv(path: Path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_csv(path: Path):
    return _read_with_csv(path)


def validate_columns(data: object, required: set[str], source_name: str) -> None:
    if hasattr(data, "columns"):
        missing = required - set(data.columns)
    else:
        first_row = data[0] if data else {}
        missing = required - set(first_row.keys())
    if missing:
        raise ValueError(f"{source_name} is missing required columns: {sorted(missing)}")


def load_dataset_bundle(base_dir: Path | None = None) -> DataBundle:
    dataset_dir = resolve_dataset_dir(base_dir)
    frames = {}
    for filename, required in REQUIRED_COLUMNS.items():
        frame = load_csv(dataset_dir / filename)
        validate_columns(frame, required, filename)
        frames[filename] = frame
    return DataBundle(
        messages=frames["messages.csv"],
        users=frames["users.csv"],
        groups=frames["groups.csv"],
        business_accounts=frames["business_accounts.csv"],
        group_members=frames["group_members.csv"],
        user_business_history=frames["user_business_history.csv"],
        message_history=frames["message_history.csv"],
        message_events=frames["message_events.csv"],
        daily_notification_summary=frames["daily_notification_summary.csv"],
        images=frames["images.csv"],
        voice_notes=frames["voice_notes.csv"],
    )
