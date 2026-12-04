"""Collect comparable answer records for all models and prompt styles.

Real scores require gold rows from Member 2 and a selected provider adapter.
This module deliberately records raw outputs rather than inventing quality
scores from unverified example rows.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping, Sequence

from milestone3.src.grounded_answer import AnswerClient, GroundingContext, answer_with_model


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    context: GroundingContext


def collect_answer_records(
    cases: Iterable[EvaluationCase],
    model_ids: Sequence[str],
    client: AnswerClient,
    styles: Sequence[str] = ("zero_shot", "few_shot"),
) -> list[dict[str, Any]]:
    """Hold question and retrieved rows fixed for each model/style pair."""
    if len(model_ids) < 3 or len(set(model_ids)) != len(model_ids):
        raise ValueError("Evaluation requires at least three distinct models")
    if not styles or any(style not in {"zero_shot", "few_shot"} for style in styles):
        raise ValueError("Use zero_shot and/or few_shot prompt styles")
    records = []
    for case in cases:
        for style in styles:
            for model_id in model_ids:
                answer = answer_with_model(case.context, model_id, client, style=style)
                records.append({
                    "case_id": case.case_id,
                    "question": case.context.question,
                    "intent": case.context.intent,
                    "entities": dict(case.context.entities),
                    "retrieved_rows": [dict(row) for row in case.context.rows],
                    "scope": case.context.scope,
                    "prompt_style": style,
                    **asdict(answer),
                })
    return records


def usage_summary(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Summarize observed latency and token usage, preserving unknown counts."""
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for record in records:
        groups.setdefault((record["model_id"], record["prompt_style"]), []).append(record)
    summary = []
    for (model_id, style), items in sorted(groups.items()):
        successful = [item for item in items if not item["used_fallback"] and item["prompt"] is not None]
        def mean_known(key: str) -> float | None:
            values = [item[key] for item in successful if item[key] is not None]
            return sum(values) / len(values) if values else None
        summary.append({
            "model_id": model_id,
            "prompt_style": style,
            "total_cases": len(items),
            "successful_calls": len(successful),
            "mean_latency_seconds": mean_known("latency_seconds"),
            "mean_input_tokens": mean_known("input_tokens"),
            "mean_output_tokens": mean_known("output_tokens"),
        })
    return summary
