"""Compare fixed LLMs on five frozen, real M1 prediction explanations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from milestone3.evaluation.evaluate_llms import EvaluationCase
from milestone3.evaluation.run_real_llm_eval import (
    ProviderRequestRejected, RateLimitAwareClient, RateLimitReached, collect_real_records,
)
from milestone3.src.groq_client import GroqClient
from milestone3.src.grounded_answer import GroundingContext
from milestone3.src.llm_models import DEFAULT_PROVIDER, MODEL_IDS_BY_PROVIDER, model_ids_for
from milestone3.src.openrouter_client import OpenRouterClient


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "evaluation" / "results" / "prediction_local_cases.json"
DEFAULT_OUTPUT = ROOT / "evaluation" / "results" / "llm_prediction_explanations.jsonl"
GROQ_OUTPUT = ROOT / "evaluation" / "results" / "groq_prediction_explanations.jsonl"


def build_prediction_cases(report: Mapping[str, Any]) -> list[EvaluationCase]:
    """Keep the post-race outcome out of each model's pre-race context."""
    cases = report["cases"]
    if len(cases) < 5 or not {case["predicted_label"] for case in cases} >= {
        "Podium Finish", "No Podium Finish",
    }:
        raise ValueError("Need five real cases covering both predicted classes")
    output = []
    for case in cases:
        if not case["shap_additivity_verified"]:
            raise ValueError("Local SHAP explanation failed additivity verification")
        explanation = case["local_explanation"]
        row = {
            "podium_probability": case["probability"],
            "decision_threshold": case["threshold"],
            "predicted_label": case["predicted_label"],
            "shap_space": explanation["space"],
            "top_positive_contributors": explanation["top_positive_contributors"],
            "top_negative_contributors": explanation["top_negative_contributors"],
        }
        driver_id, race_id = case["driver_id"], case["race_id"]
        context = GroundingContext(
            question=f"Explain the model's podium prediction for driver ID {driver_id} at race ID {race_id}.",
            intent="podium_prediction",
            entities={"driver_id": driver_id, "race_id": race_id},
            rows=[row],
            scope=("Saved Milestone 1 model prediction and local SHAP values from pre-race features. "
                   "SHAP values describe model reliance in log-odds units, not causes. "
                   "The actual race outcome is excluded from the model prompt."),
        )
        output.append(EvaluationCase(f"prediction_{driver_id}_{race_id}", context))
    return output


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    cli.add_argument("--provider", choices=tuple(MODEL_IDS_BY_PROVIDER), default=DEFAULT_PROVIDER)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--prepare-only", action="store_true")
    cli.add_argument("--retry-errors", action="store_true")
    cli.add_argument("--min-interval-seconds", type=float)
    args = cli.parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    cases = build_prediction_cases(report)
    print(f"Prediction cases: {len(cases)}; both predicted classes included")
    if args.prepare_only:
        return 0
    output = args.output or (GROQ_OUTPUT if args.provider == "groq" else DEFAULT_OUTPUT)
    raw_client = (GroqClient.from_env(timeout_seconds=60) if args.provider == "groq"
                  else OpenRouterClient.from_env(timeout_seconds=60))
    interval = args.min_interval_seconds if args.min_interval_seconds is not None else (
        10.0 if args.provider == "groq" else 3.2
    )
    try:
        records = collect_real_records(
            cases, model_ids_for(args.provider), ("zero_shot", "few_shot"),
            RateLimitAwareClient(raw_client, provider=args.provider),
            output, retry_errors=args.retry_errors,
            min_interval_seconds=interval,
        )
    except (RateLimitReached, ProviderRequestRejected) as exc:
        print(exc)
        return 2
    print(f"Saved {len(records)} prediction answer records to {output}")
    return int(any(record["error"] for record in records))


if __name__ == "__main__":
    raise SystemExit(main())
