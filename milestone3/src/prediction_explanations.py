"""Local SHAP explanations and optional pre-race graph context for predictions."""

from __future__ import annotations

import json
import math
import warnings
from pathlib import Path
from typing import Any, Mapping

from .pre_race_features import FEATURE_ORDER
from .prediction import ArtifactLoadError, PodiumPredictionService, PredictionError


class ShapExplanationError(PredictionError):
    """Raised when an exact saved-model row cannot be explained safely."""


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


class PodiumPredictionExplainer:
    """TreeExplainer wrapper for the imputed, unscaled LightGBM input row."""

    def __init__(self, predictor: PodiumPredictionService | None = None) -> None:
        self.predictor = predictor or PodiumPredictionService()
        self._tree_explainer: Any | None = None
        self._global_importance: dict[str, float] | None = None

    def _load(self) -> None:
        self.predictor._load_artifacts()
        if self._tree_explainer is not None:
            return
        try:
            import shap
            self._tree_explainer = shap.TreeExplainer(self.predictor._model)
            importance_path = self.predictor.artifacts_dir / "shap_global_importance.json"
            with importance_path.open(encoding="utf-8") as file:
                importance = json.load(file)
            self._global_importance = {item["feature"]: float(item["mean_abs_shap"]) for item in importance}
            if set(self._global_importance) != set(FEATURE_ORDER):
                raise ValueError("global importance feature set differs from model metadata")
        except FileNotFoundError as exc:
            raise ArtifactLoadError("Missing saved global SHAP importance artifact") from exc
        except ImportError as exc:
            raise ShapExplanationError("SHAP is required for local prediction explanations") from exc
        except Exception as exc:
            raise ShapExplanationError("Unable to initialize local TreeExplainer") from exc

    def explain(self, prediction: Mapping[str, Any]) -> dict[str, Any]:
        """Explain the exact model-input row returned by the predictor.

        Values are SHAP contributions to the positive class's raw margin
        (log-odds), not causal effects. Additivity is checked against the
        model's raw score and its sigmoid probability.
        """
        self._load()
        if prediction.get("execution_status") != "success":
            raise ShapExplanationError("Only successful predictions can be explained")
        values = prediction.get("model_input_values")
        if not isinstance(values, Mapping) or set(values) != set(FEATURE_ORDER):
            raise ShapExplanationError("Prediction does not expose the exact imputed model input row")
        try:
            import numpy as np
            import pandas as pd
            matrix = pd.DataFrame([[values[name] for name in FEATURE_ORDER]], columns=list(FEATURE_ORDER))
            # SHAP 0.54 emits a compatibility warning for LightGBM's binary
            # return-shape transition; normalize either supported shape here.
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="LightGBM binary classifier with TreeExplainer")
                raw_values = np.asarray(self._tree_explainer.shap_values(matrix), dtype=float)
            if raw_values.ndim == 3:
                raw_values = raw_values[1]
            contributions = raw_values[0]
            expected = np.asarray(self._tree_explainer.expected_value, dtype=float)
            base_value = float(expected[-1] if expected.ndim else expected)
            raw_score = float(np.asarray(self.predictor._model.predict(matrix, raw_score=True)).reshape(-1)[0])
        except Exception as exc:
            raise ShapExplanationError("TreeExplainer could not explain the saved model input") from exc
        shap_sum = base_value + float(contributions.sum())
        reconstructed_probability = 1.0 / (1.0 + math.exp(-shap_sum))
        additivity_error = raw_score - shap_sum
        probability_error = float(prediction["probability"]) - reconstructed_probability
        feature_contributions = [
            {
                "feature": feature,
                "feature_value": float(values[feature]),
                "shap_value": float(contributions[index]),
                "global_mean_abs_shap": self._global_importance[feature],
            }
            for index, feature in enumerate(FEATURE_ORDER)
        ]
        positives = sorted((item for item in feature_contributions if item["shap_value"] > 0), key=lambda item: item["shap_value"], reverse=True)[:5]
        negatives = sorted((item for item in feature_contributions if item["shap_value"] < 0), key=lambda item: item["shap_value"])[:5]
        return {
            "space": "positive-class raw score (log-odds)",
            "base_value": base_value,
            "raw_score": raw_score,
            "reconstructed_probability": reconstructed_probability,
            "model_probability": float(prediction["probability"]),
            "additivity_error": additivity_error,
            "probability_error": probability_error,
            "additivity_verified": abs(additivity_error) <= 1e-6 and abs(probability_error) <= 1e-6,
            "feature_contributions": feature_contributions,
            "top_positive_contributors": positives,
            "top_negative_contributors": negatives,
            "interpretation": (
                "Signed contributions add to the base log-odds to give the model's raw score. "
                "Positive values raise the score and negative values lower it. Applying the sigmoid "
                "to the total gives the predicted probability. Individual contributions are in "
                "log-odds units. They describe model reliance and are not causal effects."
            ),
        }


class PredictionExperience:
    """Single Member-4-facing call for prediction, SHAP, and optional evidence."""

    def __init__(
        self,
        predictor: PodiumPredictionService | None = None,
        *,
        graph_client: Any | None = None,
        explainer: PodiumPredictionExplainer | None = None,
    ) -> None:
        self.predictor = predictor or PodiumPredictionService()
        self.graph_client = graph_client
        self.explainer = explainer or PodiumPredictionExplainer(self.predictor)

    def predict_manual(self, feature_values: Mapping[str, Any]) -> dict[str, Any]:
        result = self.predictor.predict_manual(feature_values)
        result["shap"] = self.explainer.explain(result)
        result["graph_context"] = None
        return result

    def predict_historical(self, *, driver_id: int, race_id: int, include_graph_context: bool = True) -> dict[str, Any]:
        result = self.predictor.predict_historical(driver_id=driver_id, race_id=race_id)
        result["shap"] = self.explainer.explain(result)
        result["graph_context"] = None
        if include_graph_context and self.graph_client is not None:
            selection = result["selection"]
            result["graph_context"] = self.graph_client.fetch_prediction_context(
                driver_id=selection["driver_id"], constructor_id=selection["constructor_id"],
                circuit_id=selection["circuit_id"], before_date=selection["race_date"],
            )
        return result
