"""Checks for the deterministic LLM comparison audit and its limits."""

from __future__ import annotations

from unittest import TestCase

from milestone3.evaluation.audit_saved_llm_answers import (
    PREDICTION_RECORDS, audit_prediction_explanations, audit_records,
    exact_required_facts, extra_entity_name_hints, has_literal,
)
from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records


class SavedLlmAuditTests(TestCase):
    def test_exact_values_allow_sentence_punctuation_but_not_rounding(self) -> None:
        self.assertTrue(has_literal("The threshold is 0.29.", 0.29))
        self.assertFalse(has_literal("The value is 3.9.", 3.9000000000000004))
        self.assertFalse(has_literal("It was 26 points.", 26.0))
        self.assertTrue(has_literal("The change was −8 positions.", -8))
        self.assertFalse(has_literal("It was 21 drivers.", 1))

    def test_required_facts_are_declared_by_template(self) -> None:
        found, total, missing = exact_required_facts(
            "Lewis Hamilton scored 385.5 points.", "driver_season_points",
            [{"driver_name": "Lewis Hamilton", "total_points": 385.5, "race_entries": 22}],
        )
        self.assertEqual((found, total, missing), (2, 2, []))
        with self.assertRaisesRegex(ValueError, "No declared"):
            exact_required_facts("anything", "unknown", [])

    def test_extra_known_names_are_only_review_hints(self) -> None:
        record = {"question": "How many points did Lewis Hamilton score?",
                  "retrieved_rows": [{"driver_name": "Lewis Hamilton"}],
                  "scope": "Driver points", "entities": {},
                  "answer": "Lewis Hamilton scored more than Sebastian Vettel."}
        self.assertEqual(extra_entity_name_hints(
            record, {"Lewis Hamilton", "Sebastian Vettel"}
        ), ["Sebastian Vettel"])

    def test_saved_baseline_and_prediction_audits_cover_all_answers(self) -> None:
        report, rows = audit_records(load_records(GROQ_RECORDS), load_cases())
        self.assertEqual((report["answer_count"], len(rows)), (270, 270))
        self.assertEqual(report["app_out_of_scope_refusal"]["total"], 6)
        self.assertIn("not semantic correctness", report["scope"])
        prediction = audit_prediction_explanations(load_records(PREDICTION_RECORDS))
        self.assertEqual(prediction["answer_count"], 30)
        self.assertEqual(len(prediction["checks"]), 30)
