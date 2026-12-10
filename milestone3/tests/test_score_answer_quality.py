"""Focused checks for frozen answer review and resumable prompt reruns."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from milestone3.evaluation import run_prompt_improvement
from milestone3.evaluation.score_prediction_fidelity import score as score_fidelity
from milestone3.evaluation.summarize_fewshot_improvement import summarize as summarize_fewshot
from milestone3.evaluation.score_answer_quality import (
    DEFAULT_LABELS, LABEL_FIELDS, answer_hash, load_labels, summarize_quality,
)
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records


class QualityReviewTests(unittest.TestCase):
    def test_frozen_labels_cover_every_model_answer(self) -> None:
        summary = summarize_quality(load_records(GROQ_RECORDS),
                                    load_labels(DEFAULT_LABELS), expected_count=270)
        self.assertEqual(summary["overall"]["answers"], 270)
        self.assertEqual(len(summary["by_model_style"]), 6)
        self.assertEqual(sum(row["answers"] for row in summary["by_model_style"]), 270)

    def test_review_rejects_changed_answer_and_unexplained_failure(self) -> None:
        record = {"case_id": "case", "model_id": "model", "prompt_style": "zero_shot",
                  "answer": "Answer from rows", "prompt": "prompt", "error": None}
        label = dict(zip(LABEL_FIELDS, ("case", "model", "zero_shot",
                                       answer_hash(record["answer"]), "no", "yes", "")))
        with self.assertRaisesRegex(ValueError, "evidence note"):
            summarize_quality([record], [label], expected_count=1)
        label["review_notes"] = "Wrong value"
        record["answer"] = "Different answer"
        with self.assertRaisesRegex(ValueError, "changed after review"):
            summarize_quality([record], [label], expected_count=1)

    def test_prompt_rerun_keeps_context_and_resumes(self) -> None:
        base = {"case_id": "case", "question": "Question?", "intent": "graph",
                "entities": {"id": 1}, "retrieved_rows": [{"value": 2}],
                "scope": "scope", "prompt_style": "zero_shot",
                "model_id": "model", "prompt": "TASK\nOld"}
        calls = []

        class FakeClient:
            def complete(self, model_id, prompt):
                calls.append((model_id, prompt))
                return SimpleNamespace(text="New answer", input_tokens=10,
                                       output_tokens=2)

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "trial.jsonl"
            with patch.object(run_prompt_improvement, "baseline_subset",
                              return_value=[base]), patch.object(
                    run_prompt_improvement.GroqClient, "from_env",
                    return_value=FakeClient()):
                run_prompt_improvement.run(output, min_interval_seconds=0)
                run_prompt_improvement.run(output, min_interval_seconds=0)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1], base["prompt"] +
                             run_prompt_improvement.TASK_REVISION)
            saved = json.loads(output.read_text(encoding="utf-8").strip())
            self.assertEqual(saved["retrieved_rows"], base["retrieved_rows"])
            self.assertEqual(saved["answer"], "New answer")

    def test_quality_csv_has_expected_columns(self) -> None:
        with DEFAULT_LABELS.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(tuple(csv.DictReader(stream).fieldnames or ()),
                             LABEL_FIELDS)

    def test_paired_fewshot_summary_uses_same_frozen_context(self) -> None:
        result = summarize_fewshot()
        self.assertEqual(result["pair_count"], 135)
        self.assertEqual(result["faithfulness"]["before_yes"], 128)
        self.assertEqual(result["faithfulness"]["after_yes"], 132)

    def test_prediction_top_feature_fidelity_is_scoped(self) -> None:
        result = score_fidelity()
        self.assertEqual(result["reviewed_answer_count"], 30)
        self.assertEqual(result["top_feature_identity_and_direction_correct"], 30)
        self.assertEqual(result["both_top_shap_values_exact"], 26)


if __name__ == "__main__":
    unittest.main()
