"""Score top-local-feature fidelity for the frozen 30 prediction explanations.

Fidelity here means naming the strongest positive and negative local SHAP
features with the correct direction. It does not mean every explanatory
sentence or rounded number is faithful; the report records those separately.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from milestone3.evaluation.audit_saved_llm_answers import (
    PREDICTION_RECORDS, audit_prediction_explanations,
)
from milestone3.evaluation.score_llm_eval import load_records


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "evaluation" / "results" / "groq_prediction_fidelity_summary.json"
FROZEN_FINGERPRINT = "4045050c89f6b21e75aefffb9a45ca242286b81285f23295e24107ed75a713e9"

# The 30 answer texts were read with their local SHAP rows. No top-feature
# sign reversal was found. These notes describe separate interpretation or
# exact-number issues; they do not invalidate the narrower feature metric.
INTERPRETATION_NOTES = {
    ("prediction_642_833", "openai/gpt-oss-120b", "zero_shot"):
        "Says three named positive features sum to more than 3.3; their SHAP values sum to about 3.285.",
    ("prediction_579_803", "openai/gpt-oss-20b", "zero_shot"):
        "Adds rounded probabilities and SHAP values, including 0.61 and 60.8%, outside the exact-value rule.",
    ("prediction_304_683", "openai/gpt-oss-120b", "few_shot"):
        "Compares a log-odds score directly with the 0.29 probability threshold in prose.",
}


def score() -> dict:
    records = load_records(PREDICTION_RECORDS)
    lines = ["|".join((item["case_id"], item["model_id"], item["prompt_style"],
                       hashlib.sha256(item["answer"].encode("utf-8")).hexdigest()))
             for item in records]
    fingerprint = hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()
    if fingerprint != FROZEN_FINGERPRINT:
        raise ValueError("Prediction answers differ from the reviewed snapshot")
    audit = audit_prediction_explanations(records)
    if audit["answer_count"] != 30 or audit["top_positive_and_negative_features_named"] != 30:
        raise ValueError("At least one prediction answer omits a top local feature")
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for item in audit["checks"]:
        grouped[(item["model_id"], item["prompt_style"])].append(item)
    return {
        "definition": "Both strongest positive and strongest negative local SHAP features are named (an approved human-readable alias counts) and their sign directions match the saved local row.",
        "reviewed_answer_count": 30,
        "top_feature_identity_and_direction_correct": 30,
        "exact_probability_threshold_label": audit["exact_probability_threshold_label"],
        "both_top_shap_values_exact": audit["top_shap_values_exact"],
        "by_model_style": [
            {"model_id": model, "prompt_style": style, "answers": len(items),
             "top_feature_fidelity": sum(x["top_positive_and_negative_features_named"]
                                         for x in items),
             "both_top_shap_values_exact": sum(x["top_shap_values_exact"]
                                               for x in items)}
            for (model, style), items in sorted(grouped.items())
        ],
        "interpretation_notes": [
            {"case_id": case, "model_id": model, "prompt_style": style,
             "note": note}
            for (case, model, style), note in INTERPRETATION_NOTES.items()
        ],
        "limits": "Feature identity/direction is a narrow fidelity metric. Rounded extra numbers and broader prose claims are listed as separate errors, not counted as feature-identity failures.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = score()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Top-feature fidelity: {result['top_feature_identity_and_direction_correct']}/"
          f"{result['reviewed_answer_count']}; exact top SHAP values: "
          f"{result['both_top_shap_values_exact']}/30")


if __name__ == "__main__":
    main()
