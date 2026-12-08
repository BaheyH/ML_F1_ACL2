"""Mocked end-to-end question-answering, prediction UI, logging, and Streamlit tests."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock
from urllib.error import HTTPError

from milestone3.app import STARTER_PROMPTS
from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.app_controller import (
    PROJECT_ROOT,
    HistoricalRaceCatalog,
    RetryingAnswerClient,
    UnavailableAnswerClient,
    apply_clarification_choice,
    build_prediction_grounding_context,
    compute_demo_checklist,
    compute_session_telemetry,
    explain_prediction_with_models,
    export_session_markdown,
    extract_verified_fact_tokens,
    format_answer_html,
    handle_chat_message,
    parse_and_validate_manual_inputs,
    score_race_grid,
    suggest_followup_prompts,
)
from milestone3.src.graph_visualization import (
    build_trace_tables,
    compute_graph_layout,
    constructor_livery_color,
    figure_to_png_bytes,
    format_non_causal_shap_summary,
    render_ghost_delta_html,
    render_interactive_subgraph_html,
    render_pipeline_telemetry_strip_html,
    render_probability_gauge_html,
    render_race_timing_tower_html,
    render_result_highlight_html,
    render_sector_race_bar_html,
    render_shap_chart_matplotlib,
    render_starting_grid_html,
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

        # Multi-row race_podium trace (11 nodes, 12 edges) must fit strictly inside Matplotlib bounds.
        from matplotlib.patches import FancyBboxPatch

        podium_nodes = [
            {"id": "race1073", "labels": ["Race"], "properties": {"raceId": 1073, "year": 2021, "name": "Abu Dhabi Grand Prix", "date": "2021-12-12"}},
            {"id": "res1", "labels": ["Result"], "properties": {"resultId": 1, "positionOrder": 1, "points": 26.0}},
            {"id": "res2", "labels": ["Result"], "properties": {"resultId": 2, "positionOrder": 2, "points": 18.0}},
            {"id": "res3", "labels": ["Result"], "properties": {"resultId": 3, "positionOrder": 3, "points": 15.0}},
            {"id": "drv1", "labels": ["Driver"], "properties": {"driverId": 830, "forename": "Max", "surname": "Verstappen", "code": "VER"}},
            {"id": "drv2", "labels": ["Driver"], "properties": {"driverId": 1, "forename": "Lewis", "surname": "Hamilton", "code": "HAM"}},
            {"id": "drv3", "labels": ["Driver"], "properties": {"driverId": 832, "forename": "Carlos", "surname": "Sainz", "code": "SAI"}},
            {"id": "con1", "labels": ["Constructor"], "properties": {"constructorId": 9, "name": "Red Bull"}},
            {"id": "con2", "labels": ["Constructor"], "properties": {"constructorId": 131, "name": "Mercedes"}},
            {"id": "con3", "labels": ["Constructor"], "properties": {"constructorId": 6, "name": "Ferrari"}},
            {"id": "st1", "labels": ["Status"], "properties": {"statusId": 1, "status": "Finished"}},
        ]
        podium_edges = [
            {"id": "e1", "source": "res1", "target": "race1073", "type": "FOR_RACE"},
            {"id": "e2", "source": "res2", "target": "race1073", "type": "FOR_RACE"},
            {"id": "e3", "source": "res3", "target": "race1073", "type": "FOR_RACE"},
            {"id": "e4", "source": "drv1", "target": "res1", "type": "SCORED"},
            {"id": "e5", "source": "drv2", "target": "res2", "type": "SCORED"},
            {"id": "e6", "source": "drv3", "target": "res3", "type": "SCORED"},
            {"id": "e7", "source": "res1", "target": "con1", "type": "FOR_TEAM"},
            {"id": "e8", "source": "res2", "target": "con2", "type": "FOR_TEAM"},
            {"id": "e9", "source": "res3", "target": "con3", "type": "FOR_TEAM"},
            {"id": "e10", "source": "res1", "target": "st1", "type": "HAS_STATUS"},
            {"id": "e11", "source": "res2", "target": "st1", "type": "HAS_STATUS"},
            {"id": "e12", "source": "res3", "target": "st1", "type": "HAS_STATUS"},
        ]
        coords = compute_graph_layout(podium_nodes, podium_edges, width=100.0, height=56.0)
        self.assertEqual(len(coords), 11)
        for nid, (nx, ny) in coords.items():
            self.assertGreater(nx, 0.0, f"Node {nid} x={nx} out of bounds")
            self.assertLess(nx, 100.0, f"Node {nid} x={nx} out of bounds")
            self.assertGreater(ny, 0.0, f"Node {nid} y={ny} out of bounds")
            self.assertLess(ny, 56.0, f"Node {nid} y={ny} out of bounds")

        podium_trace = {
            "template_name": "race_podium",
            "nodes": podium_nodes,
            "edges": podium_edges,
        }
        podium_fig = render_subgraph_matplotlib(podium_trace)
        self.assertIsNotNone(podium_fig)
        ax = podium_fig.axes[0]
        x_lo, x_hi = ax.get_xlim()
        y_bottom, y_top = ax.get_ylim()
        boxes = [p for p in ax.patches if isinstance(p, FancyBboxPatch)]
        self.assertEqual(len(boxes), 11)
        for box in boxes:
            self.assertGreaterEqual(box.get_x(), x_lo)
            self.assertLessEqual(box.get_x() + box.get_width(), x_hi)
            self.assertGreaterEqual(box.get_y(), y_top)
            self.assertLessEqual(box.get_y() + box.get_height(), y_bottom)
        self.assertTrue(figure_to_png_bytes(podium_fig).startswith(b"\x89PNG"))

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

        # Switch to Prediction view -> Copy Historical to What-If -> Manual invalid refusal & valid run.
        at.radio(key="active_view").set_value("Podium Prediction").run()
        self.assertEqual(len(at.exception), 0, f"Unexpected Prediction view exception: {at.exception}")

        copy_btn = next(b for b in at.button if b.label == "Copy Pre-Race Features to What-If Form")
        copy_btn.click().run()
        self.assertEqual(len(at.exception), 0, f"Copy-to-What-If raised exception: {at.exception}")
        self.assertEqual(at.session_state["pred_mode"], "Manual What-If Simulator")
        self.assertIsNotNone(at.session_state["whatif_ghost_baseline"])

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

    def test_chat_singular_win_question_asks_for_year_instead_of_rephrase(self) -> None:
        from streamlit.testing.v1 import AppTest

        app_path = PROJECT_ROOT / "milestone3" / "app.py"
        at = AppTest.from_file(str(app_path), default_timeout=20).run()
        at.chat_input[0].set_value("how many races did lewis hamilton win").run()

        self.assertEqual(len(at.exception), 0)
        turn = at.session_state["m4_session"].history[-1]
        self.assertEqual(turn["status"], "clarify_entities")
        self.assertEqual(turn["intent"], "driver_season_performance")
        self.assertEqual(turn["metric"], "wins")
        self.assertEqual(turn["entities"], {"driver_id": 1})
        self.assertEqual(turn["message"], "Please clarify year.")
        self.assertIsNone(turn["trace"])
        self.assertEqual(turn["answers"], [])

    def test_format_answer_html_renders_safe_markdown_and_escapes_scripts(self) -> None:
        raw = "Driver **Lewis Hamilton** has `17` podiums.\n<script>alert(1)</script>"
        rendered = format_answer_html(raw)
        self.assertIn("<strong", rendered)
        self.assertIn("Lewis Hamilton</strong>", rendered)
        self.assertIn("<code", rendered)
        self.assertIn("17</code>", rendered)
        self.assertIn("<br/>", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)

    def test_retrying_answer_client_retries_429_and_not_404(self) -> None:
        sleeps: list[float] = []
        inner = MagicMock()
        err_429 = HTTPError("https://openrouter.ai", 429, "Too Many Requests", hdrs=None, fp=None)
        inner.complete.side_effect = [err_429, ModelResponse("Recovered OK", 40, 12)]

        client = RetryingAnswerClient(inner, max_retries=1, retry_delay_seconds=1.5, sleep_fn=sleeps.append)
        resp = client.complete("liquid/lfm-3-1.7b:free", "prompt")
        self.assertEqual(resp.text, "Recovered OK")
        self.assertEqual(inner.complete.call_count, 2)
        self.assertEqual(sleeps, [1.5])

        sleeps.clear()
        inner_burst = MagicMock()
        inner_burst.complete.side_effect = [
            err_429,
            err_429,
            err_429,
            ModelResponse("Recovered after burst", 40, 15),
        ]
        default_client = RetryingAnswerClient(inner_burst, sleep_fn=sleeps.append)
        burst_resp = default_client.complete("liquid/lfm-3-1.7b:free", "prompt")
        self.assertEqual(burst_resp.text, "Recovered after burst")
        self.assertEqual(inner_burst.complete.call_count, 4)
        self.assertEqual(sleeps, [2.0, 4.0, 6.0])

        sleeps.clear()
        inner_404 = MagicMock()
        inner_404.complete.side_effect = HTTPError("https://openrouter.ai", 404, "Not Found", hdrs=None, fp=None)
        client_404 = RetryingAnswerClient(inner_404, max_retries=1, retry_delay_seconds=1.5, sleep_fn=sleeps.append)
        with self.assertRaises(HTTPError):
            client_404.complete("baidu/ernie-5.5-flash-preview:free", "prompt")
        self.assertEqual(inner_404.complete.call_count, 1)
        self.assertEqual(sleeps, [])

    def test_followup_suggestions_parse_ready_and_session_telemetry_export(self) -> None:
        parser = Member1Pipeline(mode="rule")
        label_index = EntityLabelIndex()
        session = ConversationSession()

        self.assertEqual(suggest_followup_prompts(session.cache, label_index=label_index), [])

        expected_starter_statuses = [
            "ready",
            "ready",
            "ready",
            "clarify_entities",
            "ready",
            "out_of_scope",
        ]
        self.assertEqual(len(STARTER_PROMPTS), len(expected_starter_statuses))
        for starter, exp_status in zip(STARTER_PROMPTS, expected_starter_statuses):
            starter_parsed = parser.parse(starter["question"], previous=None)
            self.assertEqual(
                starter_parsed["status"],
                exp_status,
                f"Starter prompt {starter['title']!r} returned {starter_parsed}",
            )

        seed_queries = [
            "How many podiums did Lewis Hamilton get in 2021?",
            "How many wins did Ferrari get in 2004?",
            "Compare Lewis Hamilton versus Nico Rosberg in race finishes in 2016.",
            "Who was the winner of the 2023 Bahrain Grand Prix?",
            "How many wins did Lewis Hamilton get at Silverstone?",
            "Where is the circuit at Monza located?",
            "Show qualifying positions from the 2019 German Grand Prix.",
            "Which driver improved the most positions from the starting grid at Monaco in 2021?",
            "What was the quickest pit stop during the 2023 Qatar GP?",
            "Who led the Grand Prix points table for 2020?",
        ]
        for query in seed_queries:
            parsed = parser.parse(query, previous=None)
            self.assertEqual(parsed["status"], "ready", f"Seed failed: {query} -> {parsed}")
            session.record_ready(parsed["intent"], parsed["metric"], parsed["entities"])
            suggestions = suggest_followup_prompts(session.cache, label_index=label_index)
            self.assertGreaterEqual(len(suggestions), 1)
            self.assertLessEqual(len(suggestions), 3)
            for chip in suggestions:
                followup_parsed = parser.parse(chip["prompt"], previous=session.cache.as_previous())
                self.assertEqual(
                    followup_parsed["status"],
                    "ready",
                    f"Follow-up '{chip}' after '{query}' did not parse ready: {followup_parsed}",
                )

        # Build representative session turns and verify telemetry + sanitized markdown export.
        test_session = ConversationSession()
        test_session.history.append(
            {
                "turn_id": test_session.next_turn_id(),
                "timestamp": "2026-12-07T10:00:00 UTC",
                "question": "How many podiums did Lewis Hamilton get in 2021?",
                "status": "success",
                "intent": "driver_season_performance",
                "metric": "podiums",
                "entities": {"driver_id": 1, "year": 2021},
                "entity_labels": {"driver_id": "Lewis Hamilton (#1)", "year": "2021"},
                "cache_snapshot": {"status": "updated", "retained_slots": []},
                "template_name": "driver_season_podiums",
                "rows": [{"podiums": 17}],
                "scope": "Driver podiums in one season.",
                "answers": [
                    {
                        "model_id": "liquid/lfm-3-1.7b:free",
                        "answer": "Lewis Hamilton scored 17 podiums.",
                        "used_fallback": False,
                        "error": None,
                        "latency_seconds": 1.45,
                        "input_tokens": 120,
                        "output_tokens": 25,
                    },
                    {
                        "model_id": "nvidia/nemotron-3-ultra-550b-a55b:free",
                        "answer": "Retrieved facts fallback.",
                        "used_fallback": True,
                        "error": "API connection error",
                        "latency_seconds": 0.27,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    },
                ],
                "trace": _sample_result_trace(),
            }
        )
        test_session.history.append(
            {
                "turn_id": test_session.next_turn_id(),
                "timestamp": "2026-12-07T10:00:10 UTC",
                "question": "What about 2020?",
                "status": "success",
                "intent": "driver_season_performance",
                "metric": "podiums",
                "entities": {"driver_id": 1, "year": 2020},
                "entity_labels": {"driver_id": "Lewis Hamilton (#1)", "year": "2020"},
                "cache_snapshot": {"status": "updated", "retained_slots": ["driver_id"]},
                "template_name": "driver_season_podiums",
                "rows": [{"podiums": 14}],
                "scope": "Driver podiums in one season.",
                "answers": [
                    {
                        "model_id": "liquid/lfm-3-1.7b:free",
                        "answer": "14 podiums in 2020.",
                        "used_fallback": False,
                        "error": None,
                        "latency_seconds": 1.15,
                        "input_tokens": 110,
                        "output_tokens": 18,
                    },
                ],
                "trace": _sample_result_trace(),
            }
        )
        test_session.history.append(
            {
                "turn_id": test_session.next_turn_id(),
                "timestamp": "2026-12-07T10:00:20 UTC",
                "question": "What is Lewis Hamilton's current salary?",
                "status": "out_of_scope",
                "message": "Out of scope: salary data is unavailable.",
                "cache_snapshot": {"status": "preserved", "retained_slots": ["driver_id", "year"]},
                "answers": [
                    {
                        "model_id": "liquid/lfm-3-1.7b:free",
                        "answer": "Out of scope: salary data is unavailable.",
                        "used_fallback": True,
                        "error": None,
                        "latency_seconds": 0.0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    }
                ],
                "trace": None,
            }
        )

        stats = compute_session_telemetry(test_session.history)
        self.assertEqual(stats["total_turns"], 3)
        self.assertEqual(stats["ready_turns"], 2)
        self.assertEqual(stats["followup_turns"], 1)
        self.assertEqual(stats["refusal_turns"], 1)
        self.assertEqual(stats["grounded_calls"], 2)
        self.assertEqual(stats["fallback_calls"], 1)
        self.assertEqual(stats["total_tokens"], 273)
        liquid_stats = next(m for m in stats["model_stats"] if m["model_id"] == "liquid/lfm-3-1.7b:free")
        self.assertEqual(liquid_stats["avg_latency_s"], 1.3)

        report_md = export_session_markdown(test_session, label_index=label_index)
        self.assertIn("Laps (Turns):** 3", report_md)
        self.assertIn("Lewis Hamilton scored 17 podiums.", report_md)
        self.assertIn("avg grounded latency 1.30s", report_md)
        self.assertIn("### T03 · out_of_scope", report_md)
        oos_section = report_md.split("### T03 · out_of_scope", 1)[1]
        self.assertIn("Out of scope: salary data is unavailable.", oos_section)
        self.assertNotIn("Cypher", oos_section)
        self.assertNotIn("Retrieval:", oos_section)

    def test_pixel_ux_widgets_sector_bar_pipeline_strip_and_starting_grid(self) -> None:
        # 1) Sector Race Bar must crown faster grounded model, never a 0.25s fallback error.
        sector_html = render_sector_race_bar_html(
            [
                {
                    "model_id": "liquid/lfm-3-1.7b:free",
                    "used_fallback": False,
                    "error": None,
                    "latency_seconds": 1.80,
                    "output_tokens": 90,
                },
                {
                    "model_id": "<script>bad</script>",
                    "used_fallback": True,
                    "error": "API connection error",
                    "latency_seconds": 0.25,
                    "output_tokens": 0,
                },
            ],
            display_names={"liquid/lfm-3-1.7b:free": "Liquid LFM3 1.7B"},
        )
        self.assertIn("PURPLE SECTOR", sector_html)
        self.assertIn("DNF · FALLBACK", sector_html)
        self.assertIn("FASTEST GROUNDED LAP: 1.80s", sector_html)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", sector_html)
        self.assertNotIn("<script>bad</script>", sector_html)

        no_winner_html = render_sector_race_bar_html(
            [
                {
                    "model_id": "m1",
                    "used_fallback": True,
                    "error": "API connection error",
                    "latency_seconds": 0.27,
                    "output_tokens": 0,
                }
            ]
        )
        self.assertNotIn("PURPLE SECTOR", no_winner_html)
        self.assertIn("NO GROUNDED MODEL", no_winner_html)

        # 2) Pipeline telemetry strip handles out_of_scope vs success accurately.
        oos_strip = render_pipeline_telemetry_strip_html({"status": "out_of_scope"})
        self.assertIn("REFUSED", oos_strip)
        self.assertIn("BYPASSED", oos_strip)
        self.assertNotIn("Cypher", oos_strip)

        ok_strip = render_pipeline_telemetry_strip_html(
            {
                "status": "success",
                "rows": [{"x": 1}, {"x": 2}],
                "trace": {"cypher": "MATCH ..."},
                "answers": [
                    {"used_fallback": False, "error": None},
                    {"used_fallback": True, "error": "API connection error"},
                ],
            }
        )
        self.assertIn("2 ROWS", ok_strip)
        self.assertIn("TRACE", ok_strip)
        self.assertIn("1/2 MIXED", ok_strip)

        # 3) Starting Grid Preview covers Front Row, Pit Lane, Grid Penalty, Overflow, & XSS.
        front_row = render_starting_grid_html(2, qual_position=2, grid_penalty=0, driver_label="Hamilton")
        self.assertIn("FRONT ROW", front_row)
        self.assertIn("HAMILTON", front_row)

        pit_lane = render_starting_grid_html(0, driver_label="<script>xss</script>")
        self.assertIn("PIT LANE START", pit_lane)
        self.assertIn("PIT LANE BOX (GRID 0)", pit_lane)
        self.assertNotIn("<script>xss</script>", pit_lane)

        penalty = render_starting_grid_html(12, qual_position=2, grid_penalty=10, driver_label="Verstappen")
        self.assertIn("GRID PENALTY +10", penalty)

        overflow = render_starting_grid_html(22, driver_label="Driver")
        self.assertIn("BACK OF GRID · P22", overflow)
        self.assertIn("OVERFLOW SLOT P22", overflow)

    def test_fact_highlighter_tag_safety_and_demo_checklist(self) -> None:
        tokens = extract_verified_fact_tokens(
            [
                {
                    "driver_id": 1,
                    "driver_name": "Lewis Hamilton",
                    "season_year": 2021,
                    "podiums": 17,
                    "race_entries": 12,
                }
            ]
        )
        self.assertIn("17", tokens)
        self.assertIn("12", tokens)
        self.assertIn("2021", tokens)
        self.assertIn("Lewis Hamilton", tokens)
        self.assertNotIn("1", tokens)

        rendered = format_answer_html(
            "**Lewis Hamilton** got `17` podiums in `2021` (12 top finishes).\n<script>alert(1)</script>",
            verified_tokens=tokens,
        )
        # CSS attributes or tag internals must never be altered even if "12" or "1" is in tokens.
        self.assertIn('<span class="px-fact-hit">Lewis Hamilton</span>', rendered)
        self.assertIn('<span class="px-fact-hit">17</span>', rendered)
        self.assertIn('<span class="px-fact-hit">2021</span>', rendered)
        self.assertIn('<span class="px-fact-hit">12</span>', rendered)
        self.assertIn("background:#101322;", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)

        checklist_empty = compute_demo_checklist([], has_prediction=False)
        self.assertEqual(len(checklist_empty), 5)
        self.assertTrue(all(not item["done"] for item in checklist_empty))

        checklist_full = compute_demo_checklist(
            [
                {"status": "clarify_entities", "trace": None},
                {
                    "status": "success",
                    "cache_snapshot": {"retained_slots": ["driver_id"]},
                    "trace": {"cypher": "MATCH ..."},
                },
                {"status": "out_of_scope", "trace": None},
            ],
            has_prediction=True,
        )
        self.assertTrue(all(item["done"] for item in checklist_full))

    def test_race_timing_tower_ghost_delta_and_chat_result_widgets(self) -> None:
        self.assertEqual(constructor_livery_color("Ferrari"), "#DC0000")
        self.assertEqual(constructor_livery_color("McLaren Mercedes"), "#FF8000")
        self.assertEqual(constructor_livery_color(None), "#D91E18")

        service = PodiumPredictionService()
        catalog = HistoricalRaceCatalog()
        races_2024 = catalog.races_for_season(2024)
        self.assertGreater(len(races_2024), 0)
        tower = score_race_grid(service, catalog, races_2024[0]["race_id"])
        self.assertGreaterEqual(len(tower["entries"]), 18)
        self.assertEqual(tower["entries"][0]["rank"], 1)

        first_id = tower["entries"][0]["driver_id"]
        tower_html = render_race_timing_tower_html(tower, selected_driver_id=first_id)
        self.assertIn("TIMING TOWER", tower_html)
        self.assertIn("ABOVE = PODIUM FINISH", tower_html)
        self.assertIn("ACTIVE", tower_html)

        xss_tower_html = render_race_timing_tower_html(
            {
                "race_name": "<script>gp</script>",
                "year": 2024,
                "threshold": 0.29,
                "entries": [
                    {
                        "rank": 1,
                        "driver_id": 99,
                        "driver_name": "<script>drv</script>",
                        "constructor_name": "Ferrari",
                        "grid": 1,
                        "probability": 0.75,
                    },
                    {
                        "rank": 2,
                        "driver_id": 100,
                        "driver_name": "Driver Two",
                        "constructor_name": "McLaren",
                        "grid": 12,
                        "probability": 0.15,
                    },
                ],
            },
            selected_driver_id=99,
        )
        self.assertNotIn("<script>drv</script>", xss_tower_html)
        self.assertIn("&lt;script&gt;drv&lt;/script&gt;", xss_tower_html)
        self.assertIn("#DC0000", xss_tower_html)

        delta_html = render_ghost_delta_html(
            {"probability": 0.752, "predicted_label": "Podium Finish", "grid": 1, "label": "Max · 2024"},
            {"probability": 0.214, "predicted_label": "No Podium", "grid": 11},
        )
        self.assertIn("GHOST LAP DELTA", delta_html)
        self.assertIn("-53.8 pp", delta_html)
        self.assertIn("VERDICT FLIPPED", delta_html)
        self.assertIn("GRID G1 &rarr; G11", delta_html)

        podium_html = render_result_highlight_html(
            {
                "intent": "race_results",
                "metric": "podium",
                "rows": [
                    {"race_name": "Bahrain GP", "race_date": "2023-03-05", "position_order": 1, "driver_name": "Max Verstappen", "constructor_name": "Red Bull", "points": 25},
                    {"race_name": "Bahrain GP", "race_date": "2023-03-05", "position_order": 2, "driver_name": "Sergio Perez", "constructor_name": "Red Bull", "points": 18},
                    {"race_name": "Bahrain GP", "race_date": "2023-03-05", "position_order": 3, "driver_name": "Fernando Alonso", "constructor_name": "Aston Martin", "points": 15},
                ],
            }
        )
        self.assertIn("PODIUM STAND", podium_html)
        self.assertIn("Fernando Alonso", podium_html)

        h2h_html = render_result_highlight_html(
            {
                "intent": "head_to_head",
                "metric": "race_finishes",
                "rows": [
                    {
                        "driver_a_name": "Lewis Hamilton",
                        "driver_b_name": "Nico Rosberg",
                        "driver_a_ahead": 10,
                        "driver_b_ahead": 9,
                        "ties": 0,
                        "shared_races": 21,
                    }
                ],
            }
        )
        self.assertIn("HEAD-TO-HEAD", h2h_html)
        self.assertIn("Lewis Hamilton", h2h_html)
        self.assertIn("21 SHARED", h2h_html)

        self.assertEqual(render_result_highlight_html({"intent": "driver_season_performance", "metric": "wins", "rows": [{"wins": 8}]}), "")

