"""Mocked tests for Member 2's graph retrieval coordinator."""

from __future__ import annotations

from unittest import TestCase
from unittest.mock import MagicMock

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.cypher_templates import (
    ApprovalStatus,
    CypherTemplate,
    REGISTRY,
    TemplateRegistry,
)
from milestone3.src.neo4j_client import (
    Neo4jAuthenticationError,
    Neo4jConfigurationError,
    Neo4jConnectionError,
    Neo4jQueryExecutionError,
)
from milestone3.src.retrieval_engine import ENTITY_TO_PARAMETER, RetrievalEngine


class RetrievalEngineTests(TestCase):
    def setUp(self) -> None:
        self.client = MagicMock()
        self.engine = RetrievalEngine(self.client)

    def _ready(self, intent="circuit_facts", metric="country", entities=None):
        return {
            "status": "ready", "intent": intent, "metric": metric,
            "entities": {"circuit_id": 1} if entities is None else entities,
            "missing": [], "ambiguous": [], "needs_clarification": False,
        }

    def _client_success(self, rows=None):
        self.client.execute.return_value = {
            "intent": "circuit_facts", "metric": "country", "template_name": "circuit_country",
            "columns": ["circuit_id", "circuit_name", "country"],
            "rows": [{"circuit_id": 1, "circuit_name": "Albert Park", "country": "Australia"}] if rows is None else rows,
            "row_count": 1 if rows is None else len(rows), "execution_status": "success",
        }

    def test_success_maps_canonical_entities_to_template_parameters(self):
        self._client_success()
        parsed = self._ready(entities={"circuit_id": 1, "year": 2024, "query": "MATCH (n)"})
        response = self.engine.retrieve(parsed)
        self.assertEqual(response["status"], "success")
        self.assertEqual(response["template_name"], "circuit_country")
        self.assertEqual(response["parameters"], {"circuit_id": 1})
        self.client.execute.assert_called_once_with("circuit_facts", "country", {"circuit_id": 1})

    def test_missing_required_entity_returns_clarification_without_client_call(self):
        response = self.engine.retrieve(self._ready(entities={}))
        self.assertEqual(response["status"], "missing_entity")
        self.assertEqual(response["error_code"], "missing_circuit_id")
        self.client.execute.assert_not_called()

    def test_invalid_parameters_return_error_without_client_call(self):
        response = self.engine.retrieve(self._ready(entities={"circuit_id": "one"}))
        self.assertEqual(response["status"], "invalid_parameters")
        self.client.execute.assert_not_called()

    def test_malformed_parse_payloads_return_structured_errors(self):
        for payload in (None, [], "not a parser result"):
            with self.subTest(payload=payload):
                response = self.engine.retrieve(payload)
                self.assertEqual(response["status"], "invalid_parse")
                self.assertEqual(response["error_code"], "parse_not_mapping")
                self.assertEqual(response["row_count"], 0)
        for missing_field in ("intent", "metric", "entities"):
            with self.subTest(missing_field=missing_field):
                payload = self._ready()
                del payload[missing_field]
                response = self.engine.retrieve(payload)
                self.assertEqual(response["status"], "invalid_parse")
                self.assertEqual(response["error_code"], f"missing_top_level_{missing_field}")
        response = self.engine.retrieve(self._ready(entities=[("circuit_id", 1)]))
        self.assertEqual(response["status"], "invalid_parameters")
        self.assertEqual(response["error_code"], "entities_not_mapping")
        self.client.execute.assert_not_called()

    def test_unknown_intent_and_metric_are_distinguished(self):
        unknown_intent = self.engine.retrieve(self._ready(intent="unknown"))
        unknown_metric = self.engine.retrieve(self._ready(metric="unknown"))
        self.assertEqual(unknown_intent["status"], "unsupported_intent")
        self.assertEqual(unknown_metric["status"], "unsupported_metric")
        self.client.execute.assert_not_called()

    def test_development_template_reaches_client_without_claiming_approval(self):
        self.client.execute.return_value = {
            "columns": ["race_id"], "rows": [{"race_id": 1}], "row_count": 1,
        }
        parsed = self._ready(intent="grid_position_gains", metric="largest_gain", entities={"race_id": 1})
        self.assertEqual(self.engine.retrieve(parsed)["status"], "pending_approval")
        self.client.execute.assert_not_called()
        response = RetrievalEngine(self.client, allow_development=True).retrieve(parsed)
        self.assertEqual(response["status"], "success")
        self.assertEqual(response["template_name"], "grid_largest_gain")
        self.assertEqual(response["policy_status"], "pending_team_approval")
        self.client.execute.assert_called_once_with("grid_position_gains", "largest_gain", {"race_id": 1})

    def test_empty_result_is_not_a_database_failure(self):
        self._client_success(rows=[])
        response = self.engine.retrieve(self._ready())
        self.assertEqual(response["status"], "empty_result")
        self.assertEqual(response["row_count"], 0)

    def test_database_errors_are_distinguished(self):
        for error in (
            Neo4jConfigurationError("missing"),
            Neo4jAuthenticationError("bad auth"),
            Neo4jConnectionError("down"),
        ):
            with self.subTest(error=type(error).__name__):
                self.client.execute.side_effect = error
                response = self.engine.retrieve(self._ready())
                self.assertEqual(response["status"], "database_connection_error")
                self.assertEqual(response["error_code"], "database_connection_error")
                self.client.reset_mock()
        self.client.execute.side_effect = Neo4jQueryExecutionError("bad query")
        response = self.engine.retrieve(self._ready())
        self.assertEqual(response["status"], "query_execution_error")
        self.assertEqual(response["error_code"], "query_execution_error")

    def test_special_routes_bypass_graph_retrieval(self):
        for status in ("prediction_view", "out_of_scope", "clarify_intent", "clarify_metric", "clarify_entities"):
            with self.subTest(status=status):
                response = self.engine.retrieve({"status": status, "intent": None, "metric": None, "entities": {}})
                self.assertEqual(response["status"], status)
        self.client.execute.assert_not_called()

    def test_member1_ambiguity_bypasses_graph_retrieval(self):
        parsed = self._ready()
        parsed.update({"needs_clarification": True, "ambiguous": [{"type": "driver"}]})
        response = self.engine.retrieve(parsed)
        self.assertEqual(response["status"], "missing_entity")
        self.client.execute.assert_not_called()

    def test_every_registered_template_parameter_has_an_entity_mapping(self):
        for template in REGISTRY.list_templates():
            with self.subTest(template=template.name):
                declared = template.required_parameters + template.optional_parameters
                self.assertTrue(set(declared).issubset(ENTITY_TO_PARAMETER))

    def test_unmapped_template_parameter_returns_integration_error_without_client_call(self):
        template = CypherTemplate(
            name="custom_unmapped",
            intent="custom_intent",
            metric="custom_metric",
            query="MATCH (n) WHERE n.futureId = $future_id RETURN n.futureId AS future_id LIMIT 1",
            required_parameters=("future_id",),
            optional_parameters=(),
            result_columns=("future_id",),
            description="Test-only future parameter.",
            aggregation="Bounded projection.",
            approval_status=ApprovalStatus.APPROVED,
            parameter_types=(("future_id", int),),
        )
        engine = RetrievalEngine(self.client, registry=TemplateRegistry((template,)))
        response = engine.retrieve(self._ready(
            intent="custom_intent", metric="custom_metric", entities={"future_id": 1}
        ))
        self.assertEqual(response["status"], "integration_error")
        self.assertEqual(response["error_code"], "unmapped_template_parameter")
        self.assertEqual(response["template_name"], "custom_unmapped")
        self.client.execute.assert_not_called()

    def test_actual_member1_rule_pipeline_payloads_route_safely(self):
        pipeline = Member1Pipeline(mode="rule")

        self._client_success()
        ready = pipeline.parse("Where is the 2019 German Grand Prix circuit located?")
        response = self.engine.retrieve(ready)
        self.assertEqual(ready["status"], "ready")
        self.assertEqual(response["status"], "success")
        self.client.execute.assert_called_once_with("circuit_facts", "location", {"circuit_id": 10})

        self.client.reset_mock()
        clarification = pipeline.parse("How many points did Schumacher score in 2000?")
        clarification_response = self.engine.retrieve(clarification)
        self.assertEqual(clarification["status"], "clarify_entities")
        self.assertEqual(clarification_response["status"], "clarify_entities")

        out_of_scope = pipeline.parse("What is the weather tomorrow?")
        out_of_scope_response = self.engine.retrieve(out_of_scope)
        self.assertEqual(out_of_scope["status"], "out_of_scope")
        self.assertEqual(out_of_scope_response["status"], "out_of_scope")

        prediction = pipeline.parse("Predict Lewis Hamilton at the 2024 Monaco Grand Prix.")
        prediction_response = self.engine.retrieve(prediction)
        self.assertEqual(prediction["status"], "prediction_view")
        self.assertEqual(prediction_response["status"], "prediction_view")
        self.client.execute.assert_not_called()


if __name__ == "__main__":
    import unittest

    unittest.main()
