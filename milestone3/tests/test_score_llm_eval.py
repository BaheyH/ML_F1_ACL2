"""Checks for honest automated hints and the PDF's forty-question review sheet."""

from __future__ import annotations

from collections import Counter
from unittest import TestCase

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import (
    rating_rows, selected_rating_case_ids, summarize, unsupported_numbers,
)
from milestone3.src.llm_models import DEFAULT_MODEL_IDS, OPENROUTER_MODEL_IDS


class ScoreLlmEvalTests(TestCase):
    def test_numeric_flags_are_review_hints_not_claimed_quality_scores(self) -> None:
        case = load_cases()[0]
        record = {
            "case_id": case["id"], "model_id": DEFAULT_MODEL_IDS[0],
            "prompt_style": "zero_shot", "question": case["question"],
            "intent": case["expected_intent"], "entities": case["expected_entities"],
            "retrieved_rows": case["gold_facts"], "scope": "Driver points in one season.",
            "answer": "Lewis Hamilton scored 385.5 points in 2021.",
            "prompt": "real prompt", "error": None, "used_fallback": False,
            "latency_seconds": 1.0, "input_tokens": 20, "output_tokens": 10,
        }
        self.assertEqual(unsupported_numbers(record), [])
        self.assertEqual(unsupported_numbers({**record, "answer": "He scored 386.5 points."}), ["386.5"])
        summary = summarize([record], load_cases())
        self.assertFalse(summary["complete"])
        self.assertNotIn("correctness", summary)

    def test_sheet_covers_four_questions_per_graph_intent_and_every_model(self) -> None:
        cases = load_cases()
        chosen = selected_rating_case_ids(cases)
        self.assertEqual(len(chosen), 40)
        by_id = {case["id"]: case for case in cases}
        self.assertEqual(set(Counter(by_id[case_id]["expected_intent"] for case_id in chosen).values()), {4})
        records = []
        for case_id in chosen:
            case = by_id[case_id]
            for model in DEFAULT_MODEL_IDS:
                for style in ("zero_shot", "few_shot"):
                    records.append({
                        "case_id": case_id, "intent": case["expected_intent"],
                        "question": case["question"], "model_id": model,
                        "prompt_style": style, "entities": case["expected_entities"],
                        "retrieved_rows": case["gold_facts"],
                        "scope": "Recorded graph scope.", "answer": "Review this answer.",
                        "prompt": "prompt", "error": None,
                    })
        rows = rating_rows(records, cases)
        self.assertEqual(len(rows), 120)
        self.assertTrue(all(row["prompt_style"] == "zero_shot" for row in rows))
        self.assertTrue(all(row["fluency_rater_1_1_to_5"] == "" and
                            row["fluency_rater_2_1_to_5"] == "" for row in rows))
        self.assertTrue(all(row["causal_rater_1_yes_no"] == "" and
                            row["causal_rater_2_yes_no"] == "" for row in rows))
        partial = rating_rows(records[:1], cases, partial=True)
        self.assertEqual(len(partial), 1)
        few_rows = rating_rows(records, cases, style="few_shot")
        self.assertEqual(len(few_rows), 120)

    def test_openrouter_lineup_is_scored_separately_from_groq_default(self) -> None:
        case = load_cases()[0]
        records = [{
            "case_id": case["id"], "model_id": model, "prompt_style": "zero_shot",
            "question": case["question"], "intent": case["expected_intent"],
            "entities": case["expected_entities"], "retrieved_rows": case["gold_facts"],
            "scope": "Graph scope", "answer": "Retrieved answer", "prompt": "prompt",
            "error": None, "used_fallback": False,
            "latency_seconds": 1.0, "input_tokens": 20,
            "output_tokens": 10,
        } for model in OPENROUTER_MODEL_IDS]
        summary = summarize(records, load_cases(), model_ids=OPENROUTER_MODEL_IDS)
        self.assertEqual(summary["model_ids"], list(OPENROUTER_MODEL_IDS))
        self.assertEqual(summary["rating_successful_answers"], 3)
        self.assertEqual(len(rating_rows(records, load_cases(), partial=True,
                                         model_ids=OPENROUTER_MODEL_IDS)), 3)
        with self.assertRaises(ValueError):
            summarize(records, load_cases())

