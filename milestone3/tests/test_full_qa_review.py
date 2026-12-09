"""Focused checks for the full 270-answer human review workflow."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.full_qa_review import (
    assigned_items, assignment_map, assignment_rows, item_key, load_groq_items, load_ratings,
    review_items, save_rating, summarize_ratings, validate_rating,
)
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records


class FullQaReviewTests(TestCase):
    def test_review_set_is_exactly_the_real_graph_answers(self) -> None:
        items = load_groq_items()
        self.assertEqual(len(items), 270)
        self.assertEqual(len({item_key(item) for item in items}), 270)
        self.assertEqual(len({item["case_id"] for item in items}), 45)
        self.assertEqual({item["prompt_style"] for item in items}, {"zero_shot", "few_shot"})
        self.assertTrue(all(item["prompt"] and not item["error"] and
                            not item["used_fallback"] for item in items))
        raw = load_records(GROQ_RECORDS)
        self.assertEqual(len(raw) - len(items), 18)
        missing = [record for record in raw if item_key(record) != item_key(items[0])]
        with self.assertRaisesRegex(ValueError, "Expected 270"):
            review_items(missing, load_cases())

    def test_ratings_save_resume_and_reject_changed_source_or_stale_tab(self) -> None:
        all_items = load_groq_items()
        items = [all_items[0], all_items[6]]  # same model/style, different questions
        first = items[0]
        rating = {
            "fluency": 4, "causal_language": "no", "notes": "Clear enough",
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "rater_1.json"
            saved = save_rating(path, items, {}, first, rating)
            self.assertEqual(load_ratings(path, items), saved)
            self.assertEqual(len(saved), 1)
            with self.assertRaisesRegex(ValueError, "another tab"):
                save_rating(path, items, {}, items[1], rating)
            altered = [{**first, "answer": "Changed answer"}, items[1]]
            with self.assertRaisesRegex(ValueError, "source changed"):
                load_ratings(path, altered)

    def test_rating_validation_requires_actual_human_choices(self) -> None:
        with self.assertRaisesRegex(ValueError, "Fluency"):
            validate_rating({"fluency": "5", "causal_language": "no"})
        with self.assertRaisesRegex(ValueError, "Causal"):
            validate_rating({"fluency": 5, "causal_language": ""})

    def test_assignment_splits_all_answers_evenly_without_overlap(self) -> None:
        items = load_groq_items()
        cases = load_cases()
        assignments = assignment_map(items, cases)
        self.assertEqual((len(assignments[1]), len(assignments[2])), (135, 135))
        self.assertFalse(assignments[1] & assignments[2])
        self.assertEqual(assignments[1] | assignments[2], {item_key(item) for item in items})
        for case_id, style in {(item["case_id"], item["prompt_style"]) for item in items}:
            group = {item_key(item) for item in items
                     if item["case_id"] == case_id and item["prompt_style"] == style}
            self.assertTrue(group <= assignments[1] or group <= assignments[2])
        self.assertEqual(len(assigned_items(items, 1)), 135)
        for style in ("zero_shot", "few_shot"):
            self.assertTrue(any(item["prompt_style"] == style and
                                item_key(item) in assignments[1] for item in items))
            self.assertTrue(any(item["prompt_style"] == style and
                                item_key(item) in assignments[2] for item in items))
        rows = assignment_rows(items, cases)
        self.assertEqual(len(rows), 90)
        self.assertEqual(sum(row["assigned_rater"] == 1 for row in rows), 45)
        self.assertEqual(sum(row["assigned_rater"] == 2 for row in rows), 45)

    def test_summary_waits_for_both_assignments(self) -> None:
        items = load_groq_items()
        assignments = assignment_map(items, load_cases())
        yes = {"fluency": 5, "causal_language": "no"}
        no = {"fluency": 4, "causal_language": "yes"}
        first = {key: yes for key in assignments[1]}
        second = {key: yes for key in assignments[2]}
        self.assertFalse(summarize_ratings(items, first, {})["complete"])
        changed_key = next(iter(assignments[2]))
        second[changed_key] = no
        summary = summarize_ratings(items, first, second)
        self.assertTrue(summary["complete"])
        self.assertEqual((summary["rater_1_expected"], summary["rater_2_expected"]), (135, 135))
        self.assertEqual(sum(x["answers"] for x in summary["model_style_metrics"]), 270)
        self.assertEqual(sum(x["causal_flag_count"] for x in summary["model_style_metrics"]), 1)
