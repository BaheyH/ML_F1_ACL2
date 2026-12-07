"""Human score aggregation must reject incomplete or invalid evidence."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import selected_rating_case_ids
from milestone3.evaluation.summarize_human_ratings import (
    insert_report_section, report_section, summarize_ratings,
)
from milestone3.src.llm_models import DEFAULT_MODEL_IDS, OPENROUTER_MODEL_IDS


class HumanRatingSummaryTests(TestCase):
    def _rows(self, model_ids=DEFAULT_MODEL_IDS):
        return [{
            "case_id": case_id, "model_id": model, "prompt_style": "zero_shot",
            "api_error": "", "answer": "Model answer from a row.",
            "correctness_yes_no": "yes", "faithfulness_yes_no": "yes",
            "causal_rater_1_yes_no": "no", "causal_rater_2_yes_no": "no",
            "fluency_rater_1_1_to_5": "4", "fluency_rater_2_1_to_5": "5",
        } for case_id in selected_rating_case_ids(load_cases())
          for model in model_ids]

    def test_complete_sheet_aggregates_and_report_update_is_idempotent(self):
        summary = summarize_ratings(self._rows())
        self.assertTrue(summary["complete"])
        self.assertEqual(summary["expected_answers"], 120)
        self.assertEqual([item["answers"] for item in summary["models"]], [40, 40, 40])
        self.assertEqual([item["mean_fluency_both"] for item in summary["models"]], [4.5] * 3)
        section = report_section(summary)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.md"
            path.write_text("# Report\n\nOther member results.\n", encoding="utf-8")
            insert_report_section(path, section)
            insert_report_section(path, section)
            report = path.read_text(encoding="utf-8")
        self.assertEqual(report.count("## LLM qualitative ratings"), 1)
        self.assertIn("Other member results.", report)

    def test_blank_or_bad_rating_cannot_be_reported(self):
        rows = self._rows()
        rows[0]["fluency_rater_2_1_to_5"] = ""
        summary = summarize_ratings(rows)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["fully_rated_answers"], 119)
        with self.assertRaises(ValueError):
            report_section(summary)
        rows[0]["fluency_rater_2_1_to_5"] = "6"
        with self.assertRaises(ValueError):
            summarize_ratings(rows)

    def test_openrouter_sheet_uses_its_own_three_model_ids(self):
        summary = summarize_ratings(self._rows(OPENROUTER_MODEL_IDS),
                                    model_ids=OPENROUTER_MODEL_IDS)
        self.assertTrue(summary["complete"])
        self.assertEqual([item["model_id"] for item in summary["models"]],
                         list(OPENROUTER_MODEL_IDS))
        with self.assertRaises(ValueError):
            summarize_ratings(self._rows(OPENROUTER_MODEL_IDS))

