"""Mocked integration checks for the real-row terminal smoke path."""

from __future__ import annotations

from unittest import TestCase
from unittest.mock import MagicMock

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.scripts.check_real_qa import run_question
from milestone3.src.grounded_answer import ModelResponse


class RealQaCliTests(TestCase):
    def setUp(self) -> None:
        self.parser = Member1Pipeline(mode="rule")
        self.graph = MagicMock()
        self.llm = MagicMock()

    def test_real_question_routes_bound_ids_and_gives_only_retrieved_rows_to_llm(self) -> None:
        row = {"driver_id": 1, "driver_name": "Lewis Hamilton", "season_year": 2021,
               "podiums": 17, "race_entries": 22}
        self.graph.execute.return_value = {"columns": list(row), "rows": [row]}
        self.llm.complete.return_value = ModelResponse("Lewis Hamilton had 17 podiums in 2021.", 80, 15)

        result = run_question(
            "How many podiums did Lewis Hamilton get in 2021?",
            "fixed-model", "zero_shot", parser=self.parser,
            graph=self.graph, answer_client=self.llm,
        )

        self.graph.execute.assert_called_once_with(
            "driver_season_performance", "podiums", {"driver_id": 1, "year": 2021},
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["template_name"], "driver_season_podiums")
        self.assertEqual(result["rows"], [row])
        prompt = self.llm.complete.call_args.args[1]
        self.assertIn('"podiums": 17', prompt)
        self.assertIn('"driver_id": 1', prompt)

    def test_ambiguous_name_asks_for_clarification_without_graph_or_llm(self) -> None:
        result = run_question(
            "How many points did Schumacher score in 2000?",
            "fixed-model", "zero_shot", parser=self.parser,
            graph=self.graph, answer_client=self.llm,
        )
        self.assertEqual(result["status"], "clarify_entities")
        self.graph.execute.assert_not_called()
        self.llm.complete.assert_not_called()

