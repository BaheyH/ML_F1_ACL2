"""Tests for cache retention, replacement, and follow-up behavior."""

from __future__ import annotations

from unittest import TestCase

from milestone3.src.session_state import (
    ConversationSession,
    EntityLabelIndex,
    build_clarification_options,
    resolve_clarification_choice,
)


def _sample_label_index() -> EntityLabelIndex:
    return EntityLabelIndex(
        drivers={1: "Lewis Hamilton", 3: "Nico Rosberg", 30: "Michael Schumacher", 23: "Ralf Schumacher", 830: "Max Verstappen"},
        constructors={131: "Mercedes", 9: "Red Bull"},
        circuits={9: "Silverstone Circuit (Silverstone)", 14: "Autodromo Nazionale di Monza (Monza)"},
        races={
            1060: {"race_id": 1060, "name": "British Grand Prix", "year": 2021, "circuit_id": 9, "round": 10, "date": "2021-07-18"},
            1041: {"race_id": 1041, "name": "British Grand Prix", "year": 2020, "circuit_id": 9, "round": 4, "date": "2020-08-02"},
        },
    )


class SessionStateTests(TestCase):
    def test_initial_empty_cache_and_ready_recording(self) -> None:
        session = ConversationSession()
        self.assertEqual(session.cache.status, "empty")
        self.assertIsNone(session.cache.as_previous())

        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2021})
        self.assertEqual(session.cache.status, "updated")
        self.assertEqual(session.cache.intent, "driver_season_performance")
        self.assertEqual(session.cache.metric, "podiums")
        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2021})
        self.assertEqual(set(session.cache.updated_slots), {"driver_id", "year"})
        self.assertEqual(session.cache.retained_slots, ())

    def test_followup_replaces_only_changed_slot_and_tracks_retained(self) -> None:
        session = ConversationSession()
        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2021})
        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2020})

        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2020})
        self.assertEqual(session.cache.updated_slots, ("year",))
        self.assertEqual(session.cache.retained_slots, ("driver_id",))

    def test_out_of_scope_preserves_cache_intact(self) -> None:
        session = ConversationSession()
        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2021})
        session.preserve_cache("Out-of-scope refusal")

        self.assertEqual(session.cache.status, "preserved")
        self.assertEqual(session.cache.intent, "driver_season_performance")
        self.assertEqual(session.cache.metric, "podiums")
        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2021})
        self.assertEqual(session.cache.updated_slots, ())
        self.assertEqual(set(session.cache.retained_slots), {"driver_id", "year"})

    def test_pending_clarification_does_not_overwrite_ready_cache(self) -> None:
        session = ConversationSession()
        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2021})

        pending = session.set_pending_clarification(
            "How many wins did Schumacher get in 2004?",
            {
                "status": "clarify_entities",
                "intent": "driver_season_performance",
                "metric": "wins",
                "entities": {"year": 2004},
                "missing": ["driver_id"],
                "ambiguous": [
                    {
                        "type": "driver",
                        "name": "schumacher",
                        "options": [{"id": 30, "name": "Michael Schumacher"}, {"id": 23, "name": "Ralf Schumacher"}],
                    }
                ],
                "prompt": "Please clarify schumacher.",
            },
        )
        self.assertIsNotNone(session.pending_clarification)
        self.assertEqual(session.cache.entities, {"driver_id": 1, "year": 2021})
        self.assertEqual(pending.status, "clarify_entities")

        index = _sample_label_index()
        options = build_clarification_options(pending, index)
        self.assertEqual(len(options), 2)
        resolved = resolve_clarification_choice(pending, options[0], index)
        self.assertEqual(resolved["status"], "ready")
        self.assertEqual(resolved["entities"], {"year": 2004, "driver_id": 30})
        self.assertFalse(resolved["needs_clarification"])

    def test_resolve_metric_clarification_recomputes_missing_and_ready(self) -> None:
        session = ConversationSession()
        pending = session.set_pending_clarification(
            "Lewis Hamilton 2021 stats",
            {
                "status": "clarify_metric",
                "intent": "driver_season_performance",
                "metric": None,
                "entities": {"driver_id": 1, "year": 2021},
                "missing": [],
                "ambiguous": [],
                "prompt": "Which statistic would you like?",
            },
        )
        index = _sample_label_index()
        options = build_clarification_options(pending, index)
        metric_values = {opt["value"] for opt in options}
        self.assertEqual(metric_values, {"points", "wins", "podiums", "average_finish"})

        resolved = resolve_clarification_choice(pending, {"kind": "metric", "value": "wins"}, index)
        self.assertEqual(resolved["status"], "ready")
        self.assertEqual(resolved["metric"], "wins")
        self.assertEqual(resolved["entities"], {"driver_id": 1, "year": 2021})

    def test_resolve_head_to_head_driver_replacement(self) -> None:
        session = ConversationSession()
        pending = session.set_pending_clarification(
            "Compare against Verstappen",
            {
                "status": "clarify_entities",
                "intent": "head_to_head",
                "metric": "race_finishes",
                "entities": {"driver_a_id": 1, "driver_b_id": 3, "driver_id": 830},
                "missing": [],
                "ambiguous": [{"type": "follow_up", "name": "driver replacement", "message": "Specify which driver to replace"}],
                "prompt": "Please clarify driver replacement.",
            },
        )
        index = _sample_label_index()
        options = build_clarification_options(pending, index)
        self.assertEqual(len(options), 2)
        self.assertIn("Replace Lewis Hamilton with Max Verstappen", options[0]["label"])
        self.assertIn("Replace Nico Rosberg with Max Verstappen", options[1]["label"])

        resolved = resolve_clarification_choice(pending, options[1], index)
        self.assertEqual(resolved["status"], "ready")
        self.assertEqual(resolved["entities"], {"driver_a_id": 1, "driver_b_id": 830})
        self.assertNotIn("driver_id", resolved["entities"])

    def test_reset_cache_and_label_formatting(self) -> None:
        index = _sample_label_index()
        formatted = index.format_entities({"driver_id": 1, "constructor_id": 131, "circuit_id": 9, "race_id": 1060, "year": 2021})
        self.assertEqual(formatted["driver_id"], "Lewis Hamilton (#1)")
        self.assertEqual(formatted["constructor_id"], "Mercedes (#131)")
        self.assertIn("Silverstone", formatted["circuit_id"])
        self.assertEqual(formatted["race_id"], "2021 British Grand Prix (#1060)")
        self.assertEqual(formatted["year"], "2021")
        self.assertEqual(index.lookup_unique_race(9, 2021), 1060)

        session = ConversationSession()
        session.record_ready("driver_season_performance", "podiums", {"driver_id": 1, "year": 2021})
        session.reset_cache()
        self.assertEqual(session.cache.status, "cleared")
        self.assertIsNone(session.cache.intent)
        self.assertEqual(session.cache.entities, {})
        self.assertIsNone(session.cache.as_previous())
