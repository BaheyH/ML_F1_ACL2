"""Static tests for the Member 2 Cypher-template registry."""

import re
import unittest
from dataclasses import replace

from milestone3.src.cypher_templates import (
    ApprovalStatus,
    CypherTemplate,
    InvalidParameterTypeError,
    InvalidParameterValueError,
    MissingRequiredParametersError,
    PendingApprovalError,
    REGISTRY,
    TemplateRegistry,
    UnexpectedParametersError,
    UnknownIntentError,
    UnknownMetricError,
)


class TemplateRegistryTests(unittest.TestCase):
    def test_registered_count_and_exact_special_route_exclusion(self):
        pairs = {(item.intent, item.metric) for item in REGISTRY.list_templates()}
        self.assertEqual(len(pairs), 37)
        self.assertIn(("driver_season_performance", "points"), pairs)
        self.assertIn(("season_and_history", "team_changes"), pairs)
        self.assertNotIn(("podium_prediction", "predict"), pairs)

    def test_every_member1_graph_metric_is_registered(self):
        expected = {
            "driver_season_performance": {"points", "wins", "podiums", "average_finish"},
            "driver_circuit_performance": {"wins", "podiums", "average_finish", "starts"},
            "constructor_performance": {"points", "wins", "podiums", "reliability"},
            "head_to_head": {"race_finishes", "qualifying"},
            "race_results": {"winner", "podium", "top_10", "classification"},
            "circuit_facts": {"location", "altitude", "race_count", "country"},
            "qualifying_performance": {"pole", "positions", "q3_appearances", "q_times"},
            "grid_position_gains": {"largest_gain", "driver_gain", "largest_loss"},
            "pit_stops_strategy": {"fastest", "driver_count", "average_count", "driver_stops"},
            "season_and_history": {"driver_count", "team_count", "points_leader", "team_changes"},
        }
        actual = {}
        for item in REGISTRY.list_templates():
            actual.setdefault(item.intent, set()).add(item.metric)
        self.assertEqual(actual, expected)

    def test_unique_names_and_pair_mappings(self):
        templates = REGISTRY.list_templates()
        self.assertEqual(len({item.name for item in templates}), 37)
        self.assertEqual(len({(item.intent, item.metric) for item in templates}), 37)

    def test_duplicate_template_registration_is_rejected(self):
        item = REGISTRY.get("circuit_facts", "country")
        with self.assertRaises(ValueError):
            TemplateRegistry((item, item))

    def test_unknown_intent_and_metric_are_distinguished(self):
        with self.assertRaises(UnknownIntentError):
            REGISTRY.get("missing", "points")
        with self.assertRaises(UnknownMetricError):
            REGISTRY.get("driver_season_performance", "missing")

    def test_missing_required_parameter_is_detected(self):
        template = REGISTRY.get("qualifying_performance", "pole")
        with self.assertRaises(MissingRequiredParametersError) as caught:
            template.prepare_parameters({})
        self.assertEqual(caught.exception.missing, ("race_id",))
        with self.assertRaises(MissingRequiredParametersError):
            template.prepare_parameters({"race_id": None})

    def test_unexpected_and_invalid_parameter_values_are_rejected(self):
        template = REGISTRY.get("qualifying_performance", "pole")
        with self.assertRaises(UnexpectedParametersError) as caught:
            template.prepare_parameters({"race_id": 1, "driver_id": 1})
        self.assertEqual(caught.exception.unexpected, ("driver_id",))
        with self.assertRaises(InvalidParameterTypeError):
            template.prepare_parameters({"race_id": "1"})
        with self.assertRaises(InvalidParameterTypeError):
            template.prepare_parameters({"race_id": True})
        with self.assertRaises(InvalidParameterValueError):
            template.prepare_parameters({"race_id": 0})
        ranged = REGISTRY.get("constructor_performance", "points")
        with self.assertRaises(InvalidParameterValueError):
            ranged.prepare_parameters(
                {"constructor_id": 6, "start_year": 2024, "end_year": 2023}
            )

    def test_optional_parameters_are_made_explicit(self):
        template = REGISTRY.get("constructor_performance", "points")
        prepared = template.prepare_parameters({"constructor_id": 6})
        self.assertIsNone(prepared["year"])
        self.assertIsNone(prepared["start_year"])
        self.assertIsNone(prepared["end_year"])

    def test_team_approved_templates_execute_by_default(self):
        self.assertEqual(len(REGISTRY.list_templates(ApprovalStatus.APPROVED)), 37)
        self.assertEqual(len(REGISTRY.list_templates(ApprovalStatus.PENDING_TEAM_APPROVAL)), 0)
        self.assertEqual(
            REGISTRY.get("circuit_facts", "country", require_approved=True).name,
            "circuit_country",
        )
        grid = REGISTRY.get("grid_position_gains", "largest_gain", require_approved=True)
        self.assertFalse(grid.development_enabled)
        self.assertEqual(grid.approval_status, ApprovalStatus.APPROVED)

    def test_future_pending_templates_still_require_development_opt_in(self):
        grid = replace(
            REGISTRY.get("grid_position_gains", "largest_gain"),
            approval_status=ApprovalStatus.PENDING_TEAM_APPROVAL,
            development_enabled=True,
        )
        registry = TemplateRegistry((grid,))
        with self.assertRaises(PendingApprovalError):
            registry.get("grid_position_gains", "largest_gain", require_approved=True)
        self.assertIs(
            registry.get("grid_position_gains", "largest_gain", require_approved=True, allow_development=True),
            grid,
        )

    def test_every_template_is_parameterized_read_only_and_described(self):
        writes = ("CREATE", "MERGE", "DELETE", " SET ", " DROP ", "REMOVE", "LOAD CSV")
        for item in REGISTRY.list_templates():
            with self.subTest(template=item.name):
                self.assertIn("$", item.query)
                self.assertTrue(item.result_columns)
                self.assertTrue(item.description)
                self.assertTrue(item.aggregation)
                self.assertFalse(any(token in item.query.upper() for token in writes))
                declared = set(item.required_parameters + item.optional_parameters)
                self.assertEqual(set(re.findall(r"\$(\w+)", item.query)), declared)
                final_return = item.query.upper().rsplit("RETURN", 1)[-1]
                self.assertRegex(final_return, r"\b(LIMIT \d+\s*$|(?:COUNT|SUM|AVG)\()")

    def test_template_metadata_matches_declared_parameters(self):
        for item in REGISTRY.list_templates():
            with self.subTest(template=item.name):
                declared = item.required_parameters + item.optional_parameters
                self.assertEqual(tuple(key for key, _ in item.parameter_types), declared)
                self.assertTrue(all(expected is int for _, expected in item.parameter_types))
                self.assertFalse(set(item.required_parameters) & set(item.optional_parameters))

    def test_expected_result_column_metadata_is_preserved(self):
        self.assertEqual(
            REGISTRY.get("circuit_facts", "altitude").result_columns,
            ("circuit_id", "circuit_name", "altitude_metres"),
        )
        self.assertEqual(
            REGISTRY.get("pit_stops_strategy", "driver_count").result_columns,
            ("race_id", "race_name", "driver_id", "driver_name", "pit_stop_count"),
        )
        self.assertIn(
            "positions_change",
            REGISTRY.get("grid_position_gains", "largest_gain").result_columns,
        )

    def test_pit_average_aggregates_distinct_per_driver_counts(self):
        query = REGISTRY.get("pit_stops_strategy", "average_count").query
        self.assertIn("WITH DISTINCT ra,d", query)
        self.assertIn("count(DISTINCT p) AS stop_count", query)
        self.assertIn("collect(stop_count) AS per_driver_stop_counts", query)
        self.assertIn("UNWIND per_driver_stop_counts AS stop_count", query)
        self.assertIn("avg(toFloat(stop_count))", query)
        self.assertEqual(
            REGISTRY.get("pit_stops_strategy", "average_count").approval_status,
            ApprovalStatus.APPROVED,
        )


if __name__ == "__main__":
    unittest.main()
