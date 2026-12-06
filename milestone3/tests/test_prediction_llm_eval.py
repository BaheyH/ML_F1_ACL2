"""Prediction prompt contexts must exclude post-race outcomes."""

from __future__ import annotations

import json
from unittest import TestCase

from milestone3.evaluation.run_prediction_llm_eval import DEFAULT_INPUT, build_prediction_cases


class PredictionLlmEvalTests(TestCase):
    def test_five_real_predictions_have_both_classes_and_no_actual_outcome(self) -> None:
        report = json.loads(DEFAULT_INPUT.read_text(encoding="utf-8"))
        cases = build_prediction_cases(report)
        self.assertEqual(len(cases), 5)
        labels = {case.context.rows[0]["predicted_label"] for case in cases}
        self.assertEqual(labels, {"Podium Finish", "No Podium Finish"})
        for case in cases:
            row = case.context.rows[0]
            self.assertNotIn("actual_outcome", row)
            self.assertNotIn("actual_podium", row)
            self.assertIn("top_positive_contributors", row)
            self.assertIn("top_negative_contributors", row)

