"""Offline regression tests for the versioned Member 2 QA evaluation set."""

from __future__ import annotations

from unittest import TestCase
from unittest.mock import Mock

from milestone3.evaluation.evaluate_graph_retrieval import (
    evaluate_cases,
    load_cases,
    validate_dataset,
    verify_csv_gold,
    row_difference,
)
from milestone3.src.cypher_templates import REGISTRY
from milestone3.src.retrieval_trace import retrieval_trace


class GraphRetrievalEvaluationTests(TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = load_cases()

    def test_dataset_covers_every_registered_template_and_all_graph_intents(self):
        validate_dataset(self.cases)
        pairs = {(case["expected_intent"], case["expected_metric"]) for case in self.cases}
        registry_pairs = {(template.intent, template.metric) for template in REGISTRY.list_templates()}
        self.assertTrue(registry_pairs.issubset(pairs))
        self.assertEqual(
            {case["expected_intent"] for case in self.cases if case["expected_template"]},
            {template.intent for template in REGISTRY.list_templates()},
        )
        self.assertGreaterEqual(len(self.cases), 50)

    def test_all_executable_gold_facts_recompute_from_milestone2_csvs(self):
        checks = [verify_csv_gold(case) for case in self.cases]
        self.assertEqual(sum(result is True for result in checks), 47)
        self.assertEqual(sum(result is None for result in checks), 3)
        self.assertNotIn(False, checks)

    def test_offline_evaluation_routes_and_blocks_cases_without_live_neo4j(self):
        report = evaluate_cases(self.cases)
        self.assertIsNone(report["live"])
        self.assertEqual(report["routing"]["passed"], 50)
        self.assertEqual(report["routing"]["failure_categories"], {})
        observations = {item["id"]: item for item in report["routing_cases"]}
        self.assertEqual(observations["scope_weather"]["client_calls"], 0)
        self.assertEqual(observations["ambiguity_schumacher"]["client_calls"], 0)
        self.assertEqual(observations["follow_up_season"]["entities"], {"year": 2020, "driver_id": 1})
        self.assertEqual(observations["pit_absent_coverage"]["status"], "empty_result")
        self.assertEqual(observations["q3_known_zero"]["status"], "success")

    def test_full_qualifying_comparison_catches_null_or_order_drift(self):
        by_id = {case["id"]: case for case in self.cases}
        rows = by_id["qualifying_q_times"]["gold_facts"]
        self.assertEqual(len(by_id["qualifying_positions"]["gold_facts"]), 20)
        self.assertEqual(len(rows), 20)
        self.assertTrue(any(row["q3"] is None for row in rows))
        modified = [dict(row) for row in rows]
        modified[-1]["q3"] = ""
        self.assertEqual(row_difference(rows, modified)["column"], "q3")
        self.assertIsNotNone(row_difference(rows, list(reversed(rows))))

    def test_trace_only_reads_evidence_for_returned_detail_rows(self):
        client = Mock()
        facts = [{"circuit_id": 22, "circuit_name": "Suzuka Circuit", "country": "Japan"}]
        client.fetch_fact_evidence.return_value = [{
            "row_index": 0, "nodes": [{"id": "c1", "labels": ["Circuit"], "properties": {"circuitId": 22}}],
            "edges": [],
        }]
        result = {"intent": "circuit_facts", "metric": "country", "template_name": "circuit_country",
                  "status": "success", "rows": facts, "parameters": {"circuit_id": 22}}
        trace = retrieval_trace(client, {"entities": {"circuit_id": 22}}, result)
        client.fetch_fact_evidence.assert_called_once_with("circuit", facts)
        self.assertEqual(trace["evidence_status"], "verified")
        self.assertEqual(trace["nodes"][0]["properties"]["circuitId"], 22)
        client.reset_mock()
        self.assertIsNone(retrieval_trace(client, {"status": "out_of_scope"}, result))
        client.fetch_fact_evidence.assert_not_called()


if __name__ == "__main__":
    import unittest

    unittest.main()
