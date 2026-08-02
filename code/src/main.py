from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys

from .analyzers import ImageAnalyzer, TextAnalyzer, VoiceAnalyzer
from .config import Settings
from .core import RouterPipeline
from .data import DatasetIndex, build_dataset_index, resolve_dataset_dir
from .decision.engine import DecisionEngine
from .explanation import ExplanationGenerator
from .features.business_features import build_business_features
from .features.group_features import build_group_features
from .llm import OpenRouterDecisionRouter
from .output import write_output
from .retrieval import EmbeddingService, HybridRetriever


def predict_messages(index: DatasetIndex, settings: Settings) -> list[dict[str, str]]:
    """Predict the messages currently attached to an index without writing files."""
    kernel = RouterPipeline(index)
    embedding_service = EmbeddingService(settings)
    text_analyzer = TextAnalyzer(embedding_service)
    image_analyzer = ImageAnalyzer(text_analyzer, index, settings)
    voice_analyzer = VoiceAnalyzer(text_analyzer, index, settings)
    retriever = HybridRetriever(index, settings)
    llm_router = OpenRouterDecisionRouter(settings)
    decision_engine = DecisionEngine(kernel, llm_router)
    explanation_generator = ExplanationGenerator(kernel)

    rows: list[dict[str, str]] = []
    total = len(index.messages)
    for position, message in enumerate(index.messages, 1):
        print(f"[router] {position}/{total} {message.message_id} ({message.media_type or 'text'})", file=sys.stderr, flush=True)
        if message.media_type == "image":
            analysis = image_analyzer.analyze(message)
        elif message.media_type == "voice":
            analysis = voice_analyzer.analyze(message)
        else:
            analysis = text_analyzer.analyze(message.message_text, message.media_type, message.forwarded_count)

        content = analysis.signals
        analyzed_message = replace(message, message_text=analysis.clean_text or message.message_text)
        group_features = build_group_features(index, message.group_id, message.user_id) if message.group_id else None
        business_features = build_business_features(index, message.business_id, message.user_id) if message.business_id else None
        evidence = retriever.top_k(message, message.message_text or analysis.clean_text, settings.top_k_history)
        sender_trust = kernel._sender_trust(message, content)
        relationship = kernel._relationship_strength(message)
        if message.conversation_type == "personal" and sender_trust <= 0.45 and relationship <= 0.15:
            evidence = []

        user_profile = kernel.user_context_builder.build(index.users.get(message.user_id), user_id=message.user_id, dataset=index)
        decision = decision_engine.decide(
            message=analyzed_message,
            content=content,
            sender_trust=sender_trust,
            urgency=kernel.urgency_expert.score(message, content),
            importance=kernel.importance_expert.score(message, content, sender_trust, relationship),
            preference=kernel.preference_expert.score(message, content),
            risk=kernel.risk_expert.score(message, content),
            fatigue=kernel.fatigue_expert.score(message),
            evidence=evidence,
            user_profile=user_profile,
            group_profile=group_features,
            business_profile=business_features,
        )
        reason = explanation_generator.generate(message, content, decision, evidence)
        rows.append(
            {
                "message_id": message.message_id,
                "action": decision.action,
                "message_type": decision.message_type,
                "reason": reason,
                "confidence": f"{decision.confidence:.2f}",
                "evidence_message_ids": ";".join(item.message_id for item in evidence) if evidence else "none",
            }
        )

    return rows


def run_pipeline(base_dir: Path | None = None, output_path: Path | None = None) -> list[dict[str, str]]:
    """Submission entry point: predict messages.csv and write output.csv."""
    settings = Settings.load(base_dir)
    dataset_dir = resolve_dataset_dir(base_dir or settings.repo_root)
    index = build_dataset_index(dataset_dir)
    rows = predict_messages(index, settings)
    write_output(rows, output_path or settings.output_path)
    return rows


def main() -> None:
    run_pipeline()


if __name__ == "__main__":
    main()
