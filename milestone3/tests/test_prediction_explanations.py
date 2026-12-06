"""Local SHAP, evaluation, and graph-context integration tests."""

from __future__ import annotations

import json
import unittest

from milestone3.evaluation.evaluate_predictions import evaluate_historical_predictions
from milestone3.src.pre_race_features import FEATURE_ORDER
from milestone3.src.prediction_explanations import PredictionExperience


class _GraphContextStub:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def fetch_prediction_context(self, **parameters: object) -> dict[str, object]:
        self.calls.append(parameters)
        return {"execution_status": "success", "parameters": parameters, "rows": [], "row_count": 0, "trace": {}}


class PredictionExplanationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.experience = PredictionExperience()

    def test_manual_prediction_has_exact_input_row_and_shap_additivity(self) -> None:
        with open("milestone3/artifacts/known_prediction.json", encoding="utf-8") as file:
            fixture = json.load(file)
        result = self.experience.predict_manual({name: fixture["record"][name] for name in FEATURE_ORDER})
        shap = result["shap"]
        self.assertIsNone(result["graph_context"])
        self.assertEqual(list(result["model_input_values"]), list(FEATURE_ORDER))
        self.assertEqual(len(shap["feature_contributions"]), 15)
        self.assertTrue(shap["additivity_verified"])
        self.assertAlmostEqual(shap["model_probability"], result["probability"], places=12)
        self.assertIn("log-odds", shap["interpretation"])
        self.assertIn("not causal", shap["interpretation"])

    def test_historical_prediction_optionally_fetches_pre_race_context(self) -> None:
        graph = _GraphContextStub()
        result = PredictionExperience(graph_client=graph).predict_historical(driver_id=642, race_id=833)
        self.assertEqual(len(graph.calls), 1)
        parameters = graph.calls[0]
        self.assertEqual(parameters["driver_id"], 642)
        self.assertEqual(parameters["before_date"], result["selection"]["race_date"])
        self.assertEqual(result["graph_context"]["execution_status"], "success")
        self.assertEqual(result["graph_context"]["parameters"], parameters)
        self.assertEqual((result["threshold"], result["predicted_class"]), (0.29, 1))
        shap = result["shap"]
        self.assertTrue(shap["additivity_verified"])
        self.assertAlmostEqual(shap["reconstructed_probability"], result["probability"], places=12)
        self.assertEqual(
            {item["feature"]: item["feature_value"] for item in shap["feature_contributions"]},
            result["model_input_values"],
        )
        self.assertTrue(all(item["global_mean_abs_shap"] >= 0 for item in shap["feature_contributions"]))
        self.assertTrue(all(item["shap_value"] > 0 for item in shap["top_positive_contributors"]))
        self.assertTrue(all(item["shap_value"] < 0 for item in shap["top_negative_contributors"]))

    def test_five_case_evaluation_includes_false_positive_and_is_not_generalization_claim(self) -> None:
        evaluation = evaluate_historical_predictions(self.experience)
        self.assertEqual(evaluation["case_count"], 5)
        self.assertEqual(evaluation["correct_count"], 4)
        self.assertEqual(len(evaluation["false_positive_cases"]), 1)
        self.assertEqual(evaluation["false_positive_cases"][0]["driver_id"], 579)
        self.assertTrue(all(case["shap_additivity_verified"] for case in evaluation["cases"]))
        self.assertIn("not an estimate", evaluation["limitation"])


if __name__ == "__main__":
    unittest.main()
