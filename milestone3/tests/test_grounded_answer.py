"""Tests for grounded prompts, shared context, and safe failure behavior."""

import unittest

from milestone3.evaluation.evaluate_llms import EvaluationCase, collect_answer_records, usage_summary
from milestone3.src.grounded_answer import (
    API_ERROR,
    NO_DATA,
    OUT_OF_SCOPE,
    GroundingContext,
    ModelResponse,
    build_prompt,
    compare_models,
    comparison_records,
    factual_fallback,
)


class RecordingClient:
    def __init__(self, failing=()):
        self.calls = []
        self.failing = set(failing)

    def complete(self, model_id, prompt):
        self.calls.append((model_id, prompt))
        if model_id in self.failing:
            raise ConnectionError("private provider details")
        return ModelResponse("Example A has 2 podiums in the sample data.", 30, 12)


class GroundedAnswerTests(unittest.TestCase):
    def setUp(self):
        self.context = GroundingContext(
            question="How many podiums did Example A get?",
            intent="driver_season_podiums",
            entities={"driver": "Example A", "year": 2022},
            rows=[{"driver": "Example A", "season": 2022, "podiums": 2}],
            scope="The sample data covers 2022 Grand Prix results; sprint races excluded.",
        )

    def test_prompt_sections_and_example_style(self):
        zero = build_prompt(self.context)
        few = build_prompt(self.context, style="few_shot")
        self.assertIn("PERSONA\n", zero)
        self.assertIn("CONTEXT\n", zero)
        self.assertIn("TASK\n", zero)
        self.assertIn('"podiums": 2', zero)
        self.assertIn("sprint races excluded", zero)
        self.assertNotIn("Worked examples", zero)
        self.assertIn("Worked examples", few)
        self.assertIn("retrieved context is insufficient", few)

    def test_comparison_uses_identical_prompt_and_records_usage(self):
        client = RecordingClient()
        comparison = compare_models(self.context, ("model-a", "model-b"), client)
        self.assertEqual(client.calls[0][1], client.calls[1][1])
        self.assertEqual([r.model_id for r in comparison.answers], ["model-a", "model-b"])
        self.assertEqual([r.input_tokens for r in comparison.answers], [30, 30])
        self.assertTrue(all(r.latency_seconds >= 0 for r in comparison.answers))
        records = comparison_records(comparison)
        self.assertEqual(records[0]["retrieved_results"], records[1]["retrieved_results"])
        self.assertEqual(records[0]["prompt"], records[1]["prompt"])

    def test_failure_hides_provider_exception_and_keeps_raw_facts(self):
        client = RecordingClient(failing={"model-a"})
        comparison = compare_models(self.context, ("model-a", "model-b"), client)
        failed = comparison.answers[0]
        self.assertEqual(failed.error, API_ERROR)
        self.assertTrue(failed.used_fallback)
        self.assertIn('"podiums": 2', failed.answer)
        self.assertIn("sprint races excluded", failed.answer)
        self.assertNotIn("private provider details", str(failed))
        self.assertIsNone(comparison.answers[1].error)

    def test_empty_rows_and_out_of_scope_do_not_call_models(self):
        client = RecordingClient()
        for intent, expected in (("driver_season_podiums", NO_DATA), ("out_of_scope", OUT_OF_SCOPE)):
            context = GroundingContext("Question?", intent, {}, [], "")
            comparison = compare_models(context, ("model-a", "model-b"), client)
            self.assertEqual([a.answer for a in comparison.answers], [expected, expected])
            self.assertTrue(all(a.prompt is None for a in comparison.answers))
        self.assertEqual(client.calls, [])

    def test_rejects_missing_scope_and_duplicate_models(self):
        with self.assertRaises(ValueError):
            GroundingContext("Question?", "known", {}, [{"n": 2}], "")
        with self.assertRaises(ValueError):
            compare_models(self.context, ("same", "same"), RecordingClient())
        self.assertEqual(factual_fallback(self.context).count('"podiums": 2'), 1)

    def test_evaluation_holds_context_fixed_across_three_models_and_styles(self):
        client = RecordingClient()
        records = collect_answer_records(
            [EvaluationCase("case-1", self.context)],
            ("model-a", "model-b", "model-c"), client,
        )
        self.assertEqual(len(records), 6)
        self.assertEqual(len({item["prompt"] for item in records if item["prompt_style"] == "zero_shot"}), 1)
        self.assertEqual(len({item["prompt"] for item in records if item["prompt_style"] == "few_shot"}), 1)
        self.assertEqual(len({str(item["retrieved_rows"]) for item in records}), 1)
        self.assertEqual(len(usage_summary(records)), 6)
        with self.assertRaises(ValueError):
            collect_answer_records([EvaluationCase("case-1", self.context)], ("a", "b"), client)


if __name__ == "__main__":
    unittest.main()
