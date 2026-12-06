"""Focused regression tests for saved-artifact podium inference."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from milestone3.src.pre_race_features import FEATURE_ORDER, FeatureEngineeringError, Milestone1FeatureEngineer
from milestone3.src.prediction import ArtifactLoadError, PodiumPredictionService, PredictionInputError


# Spread across seasons; the values are independently checked against the
# tracked M1 modelling table below. They include both predicted classes.
HISTORICAL_CASES = ((642, 833), (744, 821), (625, 812), (579, 803), (304, 683))


class PredictionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = Milestone1FeatureEngineer()
        cls.service = PodiumPredictionService(feature_engineer=cls.engine)
        cls.processed = pd.read_csv("milestone1/data/processed/modeling_table.csv").set_index(["driverId", "raceId"])

    def test_saved_feature_order_and_threshold_are_preserved(self) -> None:
        self.assertEqual(self.service.feature_order, FEATURE_ORDER)
        self.assertEqual(self.service.threshold, 0.29)

    def test_historical_features_match_m1_processed_rows(self) -> None:
        for driver_id, race_id in HISTORICAL_CASES:
            actual = self.engine.build_historical(driver_id=driver_id, race_id=race_id)
            expected = self.processed.loc[(driver_id, race_id)]
            self.assertEqual(tuple(actual.features), FEATURE_ORDER)
            for feature in FEATURE_ORDER:
                self.assertAlmostEqual(float(actual.features[feature]), float(expected[feature]), places=10, msg=f"{driver_id}/{race_id}: {feature}")

    def test_five_historical_predictions_include_both_classes(self) -> None:
        predictions = [self.service.predict_historical(driver_id=driver_id, race_id=race_id) for driver_id, race_id in HISTORICAL_CASES]
        self.assertEqual({prediction["execution_status"] for prediction in predictions}, {"success"})
        self.assertEqual({prediction["predicted_class"] for prediction in predictions}, {0, 1})
        for prediction in predictions:
            self.assertEqual(prediction["feature_order"], list(FEATURE_ORDER))
            self.assertIsNotNone(prediction["actual_outcome"])
            self.assertNotIn("actual_outcome", prediction["feature_values"])
            self.assertGreaterEqual(prediction["probability"], 0.0)
            self.assertLessEqual(prediction["probability"], 1.0)

    def test_prediction_matches_direct_saved_model_inference(self) -> None:
        with open("milestone3/artifacts/known_prediction.json", encoding="utf-8") as file:
            fixture = json.load(file)
        values = {name: fixture["record"][name] for name in FEATURE_ORDER}
        output = self.service.predict_manual(values)
        self.service._load_artifacts()
        matrix = pd.DataFrame([[values[name] for name in FEATURE_ORDER]], columns=list(FEATURE_ORDER))
        direct_probability = self.service._model.predict_proba(self.service._imputer.transform(matrix))[0, 1]
        self.assertAlmostEqual(output["probability"], direct_probability, places=12)
        self.assertAlmostEqual(output["probability"], fixture["expected_probability"], places=4)
        self.assertEqual(output["predicted_label"], fixture["expected_class"])

    def test_manual_values_must_be_complete_and_valid(self) -> None:
        with open("milestone3/artifacts/known_prediction.json", encoding="utf-8") as file:
            fixture = json.load(file)
        values = {name: fixture["record"][name] for name in FEATURE_ORDER}
        values.pop("grid")
        with self.assertRaises(PredictionInputError):
            self.service.predict_manual(values)
        values = {name: fixture["record"][name] for name in FEATURE_ORDER}
        values["grid"] = "pole"
        with self.assertRaises(PredictionInputError):
            self.service.predict_manual(values)

    def test_historical_history_is_strictly_before_target_date(self) -> None:
        features = self.engine.build_historical(driver_id=642, race_id=833)
        self.assertEqual(features.features["driver_season_races_before"], 0)
        self.assertEqual(features.features["driver_career_starts"], 0)
        self.assertEqual(features.features["driver_season_pts_before"], 0.0)

    def test_farinas_conflicting_1955_argentine_gp_entries_are_rejected(self) -> None:
        with self.assertRaisesRegex(PredictionInputError, "ambiguous: multiple grid or constructor"):
            self.service.predict_historical(driver_id=642, race_id=792)

    def test_target_outcomes_cannot_change_pre_race_model_inputs(self) -> None:
        read_csv = pd.read_csv

        def predict_with_target_finishes(first: int, second: int):
            def read_fixture(path, *args, **kwargs):
                rows = read_csv(path, *args, **kwargs)
                if Path(path).name != "results.csv":
                    return rows
                mask = (rows["raceId"] == 1032) & (rows["driverId"] == 1)
                target = rows.loc[mask]
                # Two entries with identical pre-race facts but different
                # outcomes. Switch which entry the MS1 result ranking picks.
                return pd.concat([
                    rows.loc[~mask],
                    target.assign(positionOrder=first, points=0.0),
                    target.assign(resultId=rows["resultId"].max() + 1, positionOrder=second, points=25.0),
                ], ignore_index=True)

            with patch("pandas.read_csv", side_effect=read_fixture):
                return PodiumPredictionService().predict_historical(driver_id=1, race_id=1032)

        before = predict_with_target_finishes(5, 9)
        after = predict_with_target_finishes(12, 1)
        self.assertEqual(before["feature_values"], after["feature_values"])
        self.assertEqual(before["model_input_values"], after["model_input_values"])
        self.assertEqual(before["probability"], after["probability"])
        self.assertEqual(before["actual_outcome"]["is_podium"], 0)
        self.assertEqual(after["actual_outcome"]["is_podium"], 1)

    def test_constructor_form_matches_notebook_replay_for_discrepant_rows(self) -> None:
        for driver_id, race_id, expected in ((1, 1032, 0.7), (844, 1010, 0.55), (830, 1121, 0.55)):
            with self.subTest(driver_id=driver_id, race_id=race_id):
                features = self.engine.build_historical(driver_id=driver_id, race_id=race_id).features
                self.assertAlmostEqual(features["constructor_form_podiums_last10"], expected)

    def test_fractional_points_are_preserved_in_manual_inputs(self) -> None:
        spec = {field["name"]: field for field in self.service.manual_feature_spec()}
        values = {name: field["default"] for name, field in spec.items()}
        values.update(driver_season_pts_before=3.33, constructor_season_pts_before=4.5)
        result = self.service.predict_manual(values)
        self.assertEqual(result["model_input_values"]["driver_season_pts_before"], 3.33)
        self.assertEqual(result["model_input_values"]["constructor_season_pts_before"], 4.5)
        self.assertEqual(spec["driver_season_pts_before"]["input_type"], "number")
        self.assertEqual(spec["constructor_season_pts_before"]["input_type"], "number")
        values["grid"] = 2.5
        with self.assertRaisesRegex(PredictionInputError, "grid must be an integer"):
            self.service.predict_manual(values)

    def test_invalid_historical_ids_are_rejected(self) -> None:
        with self.assertRaises(FeatureEngineeringError):
            self.engine.build_historical(driver_id=0, race_id=833)
        with self.assertRaises(PredictionInputError):
            self.service.predict_historical(driver_id=999999, race_id=833)

    def test_missing_artifacts_fail_without_fallback_model(self) -> None:
        missing_directory = Path("milestone3/tests/nonexistent_prediction_artifacts")
        self.assertFalse(missing_directory.exists())
        with self.assertRaises(ArtifactLoadError):
            PodiumPredictionService(artifacts_dir=missing_directory).predict_historical(driver_id=642, race_id=833)
