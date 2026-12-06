"""Small, reproducible local evaluation for the Batch 3/4 prediction path."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from milestone3.src.pre_race_features import FEATURE_ORDER

from milestone3.src.prediction_explanations import PredictionExperience


HISTORICAL_EVALUATION_CASES = (
    (642, 833), (744, 821), (625, 812), (579, 803), (304, 683),
)


def evaluate_historical_predictions(experience: PredictionExperience | None = None) -> dict[str, Any]:
    """Evaluate five checked historical examples; this is not a generalization score."""
    runner = experience or PredictionExperience()
    cases: list[dict[str, Any]] = []
    for driver_id, race_id in HISTORICAL_EVALUATION_CASES:
        result = runner.predict_historical(driver_id=driver_id, race_id=race_id, include_graph_context=False)
        actual = int(result["actual_outcome"]["is_podium"])
        predicted = int(result["predicted_class"])
        cases.append({
            "driver_id": driver_id, "race_id": race_id,
            "probability": result["probability"], "threshold": result["threshold"],
            "predicted_label": result["predicted_label"], "actual_podium": actual,
            "actual_outcome": result["actual_outcome"], "correct": predicted == actual,
            "shap_additivity_verified": result["shap"]["additivity_verified"],
            "local_explanation": result["shap"],
        })
    false_positives = [case for case in cases if case["predicted_label"] == "Podium Finish" and case["actual_podium"] == 0]
    return {
        "case_count": len(cases),
        "correct_count": sum(case["correct"] for case in cases),
        "accuracy": sum(case["correct"] for case in cases) / len(cases),
        "false_positive_cases": [{key: case[key] for key in ("driver_id", "race_id", "probability")}
                                 for case in false_positives],
        "cases": cases,
        "limitation": "This five-case smoke evaluation is not an estimate of model generalization.",
    }


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    experience = PredictionExperience()
    report = evaluate_historical_predictions(experience)
    fixture_path = experience.predictor.artifacts_dir / "known_prediction.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    result = experience.predict_manual({name: fixture["record"][name] for name in FEATURE_ORDER})
    report["manual_verification"] = {
        "probability": result["probability"], "expected_probability_rounded": fixture["expected_probability"],
        "predicted_label": result["predicted_label"], "threshold": result["threshold"],
        "local_explanation": result["shap"],
        "passed": result["shap"]["additivity_verified"]
        and round(result["probability"], 4) == fixture["expected_probability"]
        and result["predicted_label"] == fixture["expected_class"],
    }
    payload = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        with args.output.open("w", encoding="utf-8") as stream:
            stream.write(payload + "\n")
        print(f"{report['correct_count']}/{report['case_count']} outcome matches. "
              f"Manual verification passed: {report['manual_verification']['passed']}.")
    else:
        print(payload)
    return int(not (report["manual_verification"]["passed"] and
                    all(case["shap_additivity_verified"] for case in report["cases"])))


if __name__ == "__main__":
    raise SystemExit(main())
