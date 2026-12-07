"""Mocked end-to-end question-answering, prediction UI, logging, and Streamlit tests."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.app_controller import (
    PROJECT_ROOT,
    UnavailableAnswerClient,
    apply_clarification_choice,
    build_prediction_grounding_context,
    explain_prediction_with_models,
    handle_chat_message,
    parse_and_validate_manual_inputs,
)
from milestone3.src.graph_visualization import (
    build_trace_tables,
    figure_to_png_bytes,
    format_non_causal_shap_summary,
    render_interactive_subgraph_html,
    render_probability_gauge_html,
    render_shap_chart_matplotlib,
    render_subgraph_matplotlib,
)
from milestone3.src.grounded_answer import API_ERROR, NO_DATA, OUT_OF_SCOPE, ModelResponse
from milestone3.src.llm_models import DEFAULT_MODEL_IDS
from milestone3.src.neo4j_client import Neo4jConnectionError
from milestone3.src.prediction import PodiumPredictionService
from milestone3.src.prediction_explanations import PredictionExperience
from milestone3.src.session_state import ConversationSession, EntityLabelIndex
from milestone3.src.tracing import REDACTED, TurnLogger


def _sample_result_trace() -> dict:
    return {
        "intent": "race_results",
        "metric": "podium",
        "entities": {"race_id": 1098},
        "template_name": "race_podium",
        "cypher": "MATCH (r:Result)-[:FOR_RACE]->(ra:Race {raceId:$race_id}) RETURN r LIMIT 3",
        "parameters": {"race_id": 1098},
        "raw_rows": [
            {"driver_id": 830, "driver_name": "Max Verstappen", "race_id": 1098, "race_name": "Bahrain Grand Prix", "position_order": 1}
        ],
        "policy_status": "approved",
        "aggregate_only": False,
        "evidence_status": "verified",
        "nodes": [
            {"id": "n_race", "labels": ["Race"], "properties": {"raceId": 1098, "year": 2023, "name": "Bahrain Grand Prix", "date": "2023-03-05"}},
            {"id": "n_res", "labels": ["Result"], "properties": {"resultId": 1, "positionOrder": 1, "grid": 1, "points": 25.0}},
            {"id": "n_drv", "labels": ["Driver"], "properties": {"driverId": 830, "forename": "Max", "surname": "Verstappen", "code": "VER"}},
            {"id": "n_con", "labels": ["Constructor"], "properties": {"constructorId": 9, "constructor_name": "Red Bull"}},
            {"id": "n_sta", "labels": ["Status"], "properties": {"statusId": 1, "status": "Finished"}},
        ],
        "edges": [
            {"id": "e1", "type": "FOR_RACE", "source": "n_res", "target": "n_race"},
            {"id": "e2", "type": "BY_DRIVER", "source": "n_res", "target": "n_drv"},
            {"id": "e3", "type": "FOR_CONSTRUCTOR", "source": "n_res", "target": "n_con"},
            {"id": "e4", "type": "HAS_STATUS", "source": "n_res", "target": "n_sta"},
        ],
        "relationship_statements": [
            "(Result)-[:FOR_RACE]->(Race)",
            "(Result)-[:BY_DRIVER]->(Driver)",
        ],
    }


class EndToEndIntegrationTests(TestCase):
    def setUp(self) -> None:
        self.parser = Member1Pipeline(mode="rule")
        self.labels = EntityLabelIndex()
        self.model_pair = (DEFAULT_MODEL_IDS[0], DEFAULT_MODEL_IDS[1])

    def test_end_to_end_happy_path_comparison_and_jsonl_logging(self) -> None:
        graph = MagicMock()
        row = {"driver_id": 1, "driver_name": "Lewis Hamilton", "season_year": 2021, "podiums": 17, "race_entries": 22}
        graph.execute.return_value = {"columns": list(row), "rows": [row]}

        llm = MagicMock()
        llm.complete.side_effect = [
            ModelResponse("Lewis Hamilton recorded 17 podiums in 2021.", 95, 14),
            ModelResponse("Hamilton achieved 17 top-three finishes in 2021.", 95, 16),
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            logger = TurnLogger(Path(tmpdir) / "turn_log.jsonl")
            session = ConversationSession(session_id="test_happy")
            turn = handle_chat_message(
                session,
                "How many podiums did Lewis Hamilton get in 2021?",
                parser=self.parser,
                graph_client=graph,
                answer_client=llm,
                model_pair=self.model_pair,
                prompt_style="zero_shot",
                classifier_mode="rule",
                label_index=self.labels,
                logger=logger,
            )

            self.assertEqual(turn["status"], "success")
            self.assertEqual(turn["template_name"], "driver_season_podiums")
            graph.execute.assert_called_once_with(
                "driver_season_performance", "podiums", {"driver_id": 1, "year": 2021}
            )
            self.assertEqual(len(turn["answers"]), 2)
            self.assertEqual(turn["answers"][0]["model_id"], self.model_pair[0])
            self.assertEqual(turn["answers"][1]["model_id"], self.model_pair[1])
            self.assertEqual(turn["answers"][0]["prompt"], turn["answers"][1]["prompt"])
            self.assertIsNotNone(turn["trace"])
            self.assertIn("cypher", turn["trace"])

            lines = logger.log_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)
            required_keys = {
                "timestamp", "session_id", "turn_id", "user_message", "intent",
                "entities", "template_name", "cypher", "parameters", "results",
                "prompt", "answer", "model_id", "latency_seconds", "input_tokens",
                "output_tokens",
            }
            for line in lines:
                payload = json.loads(line)
                self.assertTrue(required_keys <= set(payload))
                self.assertEqual(payload["parameters"], {"driver_id": 1, "year": 2021})

    def test_out_of_scope_refusal_exposes_no_trace_and_followup_keeps_cache(self) -> None:
        graph = MagicMock()
        graph.execute.side_effect = [
            {"columns": ["driver_id", "season_year", "podiums"], "rows": [{"driver_id": 1, "season_year": 2021, "podiums": 17}]},
            {"columns": ["driver_id", "season_year", "podiums"], "rows": [{"driver_id": 1, "season_year": 2020, "podiums": 14}]},
        ]
        llm = MagicMock()
        llm.complete.return_value = ModelResponse("Grounded podium answer.", 70, 10)

        session = ConversationSession(session_id="test_oos")
        t1 = handle_chat_message(
            session, "How many podiums did Lewis Hamilton get in 2021?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t1["status"], "success")
        self.assertEqual(graph.execute.call_count, 1)
        self.assertEqual(llm.complete.call_count, 2)

        t2 = handle_chat_message(
            session, "What is Lewis Hamilton's current salary?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t2["status"], "out_of_scope")
        self.assertIsNone(t2["trace"])
        self.assertIsNone(t2["trace_tables"])
        self.assertEqual(t2["answers"][0]["answer"], OUT_OF_SCOPE)
        self.assertEqual(graph.execute.call_count, 1)
        self.assertEqual(llm.complete.call_count, 2)
        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2021})

        t3 = handle_chat_message(
            session, "What about 2020?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t3["status"], "success")
        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2020})
        self.assertEqual(session.cache.updated_slots, ("year",))
        self.assertEqual(session.cache.retained_slots, ("driver_id",))
        graph.execute.assert_called_with(
            "driver_season_performance", "podiums", {"driver_id": 1, "year": 2020}
        )

    def test_ambiguous_entity_triggers_clarification_then_resolves_via_choice(self) -> None:
        graph = MagicMock()
        row = {"driver_id": 30, "driver_name": "Michael Schumacher", "season_year": 2004, "wins": 13, "race_entries": 18}
        graph.execute.return_value = {"columns": list(row), "rows": [row]}
        llm = MagicMock()
        llm.complete.return_value = ModelResponse("Michael Schumacher had 13 wins in 2004.", 80, 12)

        session = ConversationSession()
        t1 = handle_chat_message(
            session, "How many wins did Schumacher get in 2004?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t1["status"], "clarify_entities")
        graph.execute.assert_not_called()
        llm.complete.assert_not_called()
        michael_opt = next(opt for opt in t1["clarification_options"] if opt["id"] == 30)

        t2 = apply_clarification_choice(
            session, michael_opt,
            graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t2["status"], "success")
        self.assertEqual(t1["resolved_label"], michael_opt["label"])
        graph.execute.assert_called_once_with(
            "driver_season_performance", "wins", {"driver_id": 30, "year": 2004}
        )

    def test_missing_slot_triggers_clarification_and_aliases_resolve(self) -> None:
        graph = MagicMock()
        llm = MagicMock()
        session = ConversationSession()

        t_missing = handle_chat_message(
            session, "How many podiums did Lewis Hamilton get?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_missing["status"], "clarify_entities")
        graph.execute.assert_not_called()
        llm.complete.assert_not_called()

        graph.execute.return_value = {"columns": ["constructor_id", "wins"], "rows": [{"constructor_id": 131, "wins": 15}]}
        llm.complete.return_value = ModelResponse("Mercedes scored 15 wins in 2019.", 60, 10)
        t_alias = handle_chat_message(
            session, "Total team wins for merc in 2019?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_alias["status"], "success")
        graph.execute.assert_called_once_with(
            "constructor_performance", "wins", {"constructor_id": 131, "year": 2019, "start_year": None, "end_year": None}
        )

    def test_empty_result_api_fallback_and_neo4j_error_handling(self) -> None:
        graph = MagicMock()
        llm = MagicMock()
        session = ConversationSession()

        # Empty Neo4j result bypasses LLM API cleanly.
        graph.execute.return_value = {"columns": ["driver_id", "wins"], "rows": []}
        t_empty = handle_chat_message(
            session, "How many wins did Lewis Hamilton get in 1955?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_empty["status"], "empty_result")
        self.assertEqual(t_empty["answers"][0]["answer"], NO_DATA)
        llm.complete.assert_not_called()

        # API connection error fallback preserves retrieved facts and displays exact error.
        row = {"driver_id": 1, "driver_name": "Lewis Hamilton", "season_year": 2021, "podiums": 17}
        graph.execute.return_value = {"columns": list(row), "rows": [row]}
        t_fallback = handle_chat_message(
            session, "How many podiums did Lewis Hamilton get in 2021?",
            parser=self.parser, graph_client=graph, answer_client=UnavailableAnswerClient(),
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_fallback["status"], "success")
        for ans in t_fallback["answers"]:
            self.assertEqual(ans["error"], API_ERROR)
            self.assertTrue(ans["used_fallback"])
            self.assertIn("17", ans["answer"])

        # Neo4j connection failure returns sanitized message without calling LLM.
        graph.execute.side_effect = Neo4jConnectionError("Neo4j connection failed")
        t_db_err = handle_chat_message(
            session, "How many wins did Lewis Hamilton get in 2021?",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_db_err["status"], "database_connection_error")
        self.assertIn("unavailable", t_db_err["message"].lower())
        llm.complete.assert_not_called()

    def test_prediction_routing_and_manual_validation_and_shap_grounding(self) -> None:
        graph = MagicMock()
        llm = MagicMock()
        session = ConversationSession()

        t_pred = handle_chat_message(
            session, "Predict podium for Hamilton at Silverstone",
            parser=self.parser, graph_client=graph, answer_client=llm,
            model_pair=self.model_pair, label_index=self.labels,
        )
        self.assertEqual(t_pred["status"], "prediction_view")
        self.assertIsNotNone(t_pred["prediction_handoff"])
        graph.execute.assert_not_called()
        llm.complete.assert_not_called()

        service = PodiumPredictionService()
        specs = service.manual_feature_spec()
        baseline = {s["name"]: str(s["default"]) for s in specs}

        parsed, errs, edited = parse_and_validate_manual_inputs(baseline, specs)
        self.assertIsNotNone(parsed)
        self.assertEqual(errs, {})
        self.assertFalse(any(edited.values()))

        # Accept fractional points, reject fractional integer & out-of-bounds & blank.
        fractional = {**baseline, "driver_season_pts_before": "12.5"}
        parsed_f, errs_f, edited_f = parse_and_validate_manual_inputs(fractional, specs)
        self.assertIsNotNone(parsed_f)
        self.assertEqual(errs_f, {})
        self.assertTrue(edited_f["driver_season_pts_before"])

        invalid = {**baseline, "grid": "99", "is_front_row": "0.5", "driver_age": ""}
        parsed_bad, errs_bad, _ = parse_and_validate_manual_inputs(invalid, specs)
        self.assertIsNone(parsed_bad)
        self.assertEqual(set(errs_bad), {"grid", "is_front_row", "driver_age"})

        # Saved artifact historical inference + strict exclusion of actual_outcome from prompt.
        exp = PredictionExperience(service)
        hist = exp.predict_historical(driver_id=1, race_id=1032, include_graph_context=False)
        self.assertEqual(hist["threshold"], 0.29)
        self.assertTrue(hist["shap"]["additivity_verified"])

        llm.complete.return_value = ModelResponse("Pre-race model reliance summary.", 110, 20)
        cmp_out = explain_prediction_with_models(
            hist, model_pair=self.model_pair, prompt_style="zero_shot",
            answer_client=llm, label_index=self.labels,
        )
        sent_prompt = cmp_out["answers"][0]["prompt"]
        self.assertNotIn("actual_outcome", sent_prompt)
        self.assertNotIn("position_order", sent_prompt)
        summary = format_non_causal_shap_summary(hist, {s["name"]: s["label"] for s in specs})
        self.assertNotIn("causal", summary.replace("not represent causal effects", ""))

    def test_graph_visualization_xss_safe_and_matplotlib_rendering(self) -> None:
        self.assertIsNone(build_trace_tables(None))
        self.assertIsNone(render_interactive_subgraph_html(None))
        self.assertIsNone(render_subgraph_matplotlib(None))

        trace = _sample_result_trace()
        trace["nodes"][0]["properties"]["evil"] = "<script>alert(1)</script>"
        tables = build_trace_tables(trace)
        self.assertTrue(tables["has_graph"])
        self.assertEqual(len(tables["node_rows"]), 5)
        self.assertEqual(len(tables["edge_rows"]), 4)
        self.assertTrue(any("Max Verstappen" in stmt for stmt in tables["statements"]))

        svg_html = render_interactive_subgraph_html(trace)
        self.assertIsNotNone(svg_html)
        self.assertNotIn("<script>alert(1)</script>", svg_html)
        self.assertIn("\\u003cscript\\u003ealert(1)\\u003c/script\\u003e", svg_html)

        fig = render_subgraph_matplotlib(trace)
        self.assertIsNotNone(fig)
        png = figure_to_png_bytes(fig)
        self.assertTrue(png.startswith(b"\x89PNG"))

        # Single circuit node trace renders cleanly too.
        single_trace = {
            "template_name": "circuit_location",
            "nodes": [{"id": "c9", "labels": ["Circuit"], "properties": {"circuitId": 9, "circuit_name": "Silverstone", "circuit_loc": "Silverstone", "circuit_country": "UK"}}],
            "edges": [],
        }
        single_fig = render_subgraph_matplotlib(single_trace)
        self.assertIsNotNone(single_fig)
        self.assertTrue(figure_to_png_bytes(single_fig).startswith(b"\x89PNG"))

        # SHAP chart + probability gauge threshold check (0.29, never 0.5).
        hist = PredictionExperience(PodiumPredictionService()).predict_historical(
            driver_id=1, race_id=1032, include_graph_context=False
        )
        shap_fig = render_shap_chart_matplotlib(hist["shap"])
        self.assertTrue(figure_to_png_bytes(shap_fig).startswith(b"\x89PNG"))

        gauge_html = render_probability_gauge_html(0.6078, 0.29, "Podium Finish", actual_outcome={"position_order": 4, "points": 3.0, "is_podium": 0})
        self.assertIn("29.0%", gauge_html)
        self.assertNotIn("50.0%", gauge_html)

    def test_turn_logger_redacts_secrets_while_preserving_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = TurnLogger(Path(tmpdir) / "secrets.jsonl")
            written = logger.append(
                {
                    "api_key": "secret-value-123",
                    "password": "db-password",
                    "prompt": "Bearer sk-or-v1-abc123def456 and neo4j+ssc://neo4j:mysecretpass@db.neo4j.io",
                    "input_tokens": 120,
                    "output_tokens": 35,
                }
            )
            self.assertEqual(written["api_key"], REDACTED)
            self.assertEqual(written["password"], REDACTED)
            self.assertEqual(written["input_tokens"], 120)
            self.assertEqual(written["output_tokens"], 35)
            raw_text = logger.read_text()
            self.assertNotIn("secret-value-123", raw_text)
            self.assertNotIn("db-password", raw_text)
            self.assertNotIn("sk-or-v1-abc123def456", raw_text)
            self.assertNotIn("mysecretpass", raw_text)

    def test_streamlit_app_renders_chat_and_prediction_views(self) -> None:
        from streamlit.testing.v1 import AppTest

        app_path = PROJECT_ROOT / "milestone3" / "app.py"
        at = AppTest.from_file(str(app_path), default_timeout=20)
        at.run()
        self.assertEqual(len(at.exception), 0, f"Unexpected Chat view exception: {at.exception}")

        # Switch to Prediction view -> Historical tab -> Manual What-If invalid refusal & valid run.
        at.radio(key="active_view").set_value("Podium Prediction").run()
        self.assertEqual(len(at.exception), 0, f"Unexpected Prediction view exception: {at.exception}")

        at.radio(key="pred_mode").set_value("Manual What-If Simulator").run()
        self.assertEqual(len(at.exception), 0, f"Unexpected Manual mode exception: {at.exception}")

        # Invalid grid value refuses prediction without returning a probability.
        at.text_input(key="manual_grid").set_value("99").run()
        validate_btn = next(b for b in at.button if b.label == "Validate & Predict Podium")
        validate_btn.click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("Validation refused" in e.value for e in at.error))
        self.assertIsNone(at.session_state["pred_result"])

        # Valid grid computes prediction & SHAP cleanly.
        at.text_input(key="manual_grid").set_value("1").run()
        validate_btn = next(b for b in at.button if b.label == "Validate & Predict Podium")
        validate_btn.click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertIsNotNone(at.session_state["pred_result"])
        self.assertEqual(at.session_state["pred_result"]["threshold"], 0.29)
