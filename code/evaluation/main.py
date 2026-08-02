from __future__ import annotations

import argparse
import csv
from collections import Counter
import os
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "code"))

from src.config import Settings
from src.data import build_dataset_index
from src.data.joins import _load_messages
from src.main import predict_messages
from src.output import write_output


def _macro_f1(truth: list[str], predicted: list[str]) -> float:
    labels = sorted(set(truth) | set(predicted))
    scores = []
    for label in labels:
        tp = sum(a == label and b == label for a, b in zip(truth, predicted))
        fp = sum(a != label and b == label for a, b in zip(truth, predicted))
        fn = sum(a == label and b != label for a, b in zip(truth, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def _evidence_metrics(expected: list[str], predicted: list[str]) -> tuple[float, float, float]:
    precision_scores, recall_scores = [], []
    for wanted, actual in zip(expected, predicted):
        wanted_set = set() if wanted == "none" else set(wanted.split(";"))
        actual_set = set() if actual == "none" else set(actual.split(";"))
        overlap = wanted_set & actual_set
        precision_scores.append(len(overlap) / len(actual_set) if actual_set else float(not wanted_set))
        recall_scores.append(len(overlap) / len(wanted_set) if wanted_set else float(not actual_set))
    precision = sum(precision_scores) / len(precision_scores)
    recall = sum(recall_scores) / len(recall_scores)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def evaluate(use_llm: bool = False, save_predictions: bool = True) -> dict[str, float]:
    os.environ["ROUTER_USE_LLM"] = "1" if use_llm else "0"
    with (REPO_ROOT / "dataset" / "sample_messages.csv").open(newline="", encoding="utf-8") as handle:
        labelled = list(csv.DictReader(handle))

    index = build_dataset_index(REPO_ROOT / "dataset")
    index.messages = _load_messages(labelled)
    settings = Settings.load(REPO_ROOT)
    predictions = predict_messages(index, settings)
    predicted_by_id = {row["message_id"]: row for row in predictions}
    ordered_predictions = [predicted_by_id[row["message_id"]] for row in labelled]

    action_truth = [row["action"] for row in labelled]
    action_pred = [row["action"] for row in ordered_predictions]
    type_truth = [row["message_type"] for row in labelled]
    type_pred = [row["message_type"] for row in ordered_predictions]
    joint_correct = [a == b and c == d for a, b, c, d in zip(action_truth, action_pred, type_truth, type_pred)]
    confidences = [float(row["confidence"]) for row in ordered_predictions]
    expected_confidences = [float(row["confidence"]) for row in labelled]
    ev_precision, ev_recall, ev_f1 = _evidence_metrics(
        [row["evidence_message_ids"] for row in labelled],
        [row["evidence_message_ids"] for row in ordered_predictions],
    )
    metrics = {
        "action_accuracy": sum(a == b for a, b in zip(action_truth, action_pred)) / len(labelled),
        "action_macro_f1": _macro_f1(action_truth, action_pred),
        "message_type_accuracy": sum(a == b for a, b in zip(type_truth, type_pred)) / len(labelled),
        "message_type_macro_f1": _macro_f1(type_truth, type_pred),
        "joint_accuracy": sum(joint_correct) / len(labelled),
        "confidence_vs_reference_mae": sum(abs(conf - expected) for conf, expected in zip(confidences, expected_confidences)) / len(labelled),
        "confidence_correctness_mae": sum(abs(conf - float(correct)) for conf, correct in zip(confidences, joint_correct)) / len(labelled),
        "evidence_precision": ev_precision,
        "evidence_recall": ev_recall,
        "evidence_f1": ev_f1,
        "reason_non_empty_rate": sum(bool(row["reason"].strip()) for row in ordered_predictions) / len(labelled),
    }

    if save_predictions:
        write_output(ordered_predictions, REPO_ROOT / "code" / "evaluation" / "sample_predictions.csv")

    print(f"Evaluation mode: {'OpenRouter' if use_llm else 'offline deterministic'}")
    print(f"Rows: {len(labelled)} | truth actions: {dict(Counter(action_truth))}")
    for name, value in metrics.items():
        print(f"{name}: {value:.4f}")
    print("\nErrors:")
    for expected, actual in zip(labelled, ordered_predictions):
        if expected["action"] != actual["action"] or expected["message_type"] != actual["message_type"]:
            print(f"- {expected['message_id']}: expected={expected['action']}/{expected['message_type']} predicted={actual['action']}/{actual['message_type']}")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate only sample_messages.csv; never writes dataset/output.csv.")
    parser.add_argument("--llm", action="store_true", help="Enable OpenRouter for embeddings, media and final reasoning.")
    parser.add_argument("--no-save", action="store_true", help="Do not write code/evaluation/sample_predictions.csv.")
    args = parser.parse_args()
    evaluate(use_llm=args.llm, save_predictions=not args.no_save)


if __name__ == "__main__":
    main()
