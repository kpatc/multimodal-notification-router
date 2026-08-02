from __future__ import annotations

import os
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "code"))
os.environ["ROUTER_USE_LLM"] = "0"

from src.core import RouterPipeline
from src.data import build_dataset_index
from src.models import MessageRecord
from src.output.writer import OUTPUT_COLUMNS


def test_offline_pipeline_output_contract(tmp_path: Path) -> None:
    index = build_dataset_index(REPO_ROOT / "dataset")
    rows = RouterPipeline(index).predict_all()
    expected_ids = {message.message_id for message in index.messages}
    assert len(rows) == len(expected_ids)
    assert {row["message_id"] for row in rows} == expected_ids
    assert all(list(row) == OUTPUT_COLUMNS for row in rows)
    assert all(row["action"] in {"notify", "digest", "mute"} for row in rows)
    assert all(row["message_type"] in {"personal", "urgent", "event", "payment", "business_update", "promotion", "greeting", "forward", "spam", "scam", "unknown"} for row in rows)
    assert all(0.0 <= float(row["confidence"]) <= 1.0 for row in rows)


def test_otp_social_engineering_is_muted() -> None:
    pipeline = RouterPipeline(build_dataset_index(REPO_ROOT / "dataset"))
    message = MessageRecord("test", "u_001", "personal", "", "", "new_sender", None,
                            "Reply with the OTP now to keep your account active", "", "", 0)
    result = pipeline.predict_one(message)
    assert result["action"] == "mute"
    assert result["message_type"] == "scam"


def test_output_evidence_references_real_history() -> None:
    index = build_dataset_index(REPO_ROOT / "dataset")
    rows = RouterPipeline(index).predict_all()
    valid = set(index.history_by_message_id)
    for row in rows:
        evidence = row["evidence_message_ids"]
        if evidence != "none":
            assert set(evidence.split(";")) <= valid


def test_heavily_forwarded_phishing_is_muted() -> None:
    pipeline = RouterPipeline(build_dataset_index(REPO_ROOT / "dataset"))
    message = MessageRecord("test-forward", "u_001", "group", "group_005", "", "u_050", None,
                            "Fwd: verify your account at account-login.in and share OTP", "", "", 12)
    result = pipeline.predict_one(message)
    assert result["action"] == "mute"
    assert result["message_type"] in {"scam", "spam"}
