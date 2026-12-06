"""Saved-model podium inference and input validation.

This module is intentionally narrow: it loads the tracked M1 LightGBM model
and its saved median imputer, never retrains, and applies the exported 0.29
decision threshold. Batch 4 local explanations live in ``prediction_explanations``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .pre_race_features import (
    FEATURE_ORDER,
    POINTS_FEATURES,
    FeatureEngineeringError,
    Milestone1FeatureEngineer,
    validate_manual_features,
)


class PredictionError(RuntimeError):
    """Base error for a safe, user-visible prediction failure."""


class ArtifactLoadError(PredictionError):
    """Raised when required tracked inference artifacts cannot be loaded."""


class PredictionInputError(PredictionError):
    """Raised when input cannot be converted into the saved M1 feature matrix."""


_FIELD_DISPLAY = {
    "grid": ("Starting grid", "position"),
    "qual_position_imputed": ("Qualifying position after fallback", "position"),
    "grid_penalty": ("Grid minus qualifying position", "positions"),
    "qual_missing": ("Qualifying missing", "0 or 1"),
    "is_front_row": ("Front row start", "0 or 1"),
    "driver_age": ("Driver age at race", "years"),
    "driver_season_pts_before": ("Driver season points before race", "points"),
    "driver_season_podiums_before": ("Driver season podiums before race", "podiums"),
    "driver_season_races_before": ("Driver season entries before race", "entries"),
    "constructor_season_pts_before": ("Constructor season points before race", "points"),
    "constructor_season_races_before": ("Constructor season events before race", "events"),
    "driver_form_podiums_last5": ("Driver podium rate over last five entries", "fraction"),
    "constructor_form_podiums_last10": ("Constructor podium rate over last ten events", "fraction"),
    "driver_career_starts": ("Prior driver career entries", "entries"),
    "is_home_race": ("Driver home race", "0 or 1"),
}


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


class PodiumPredictionService:
    """Callable Member-4 integration surface for M1 podium inference.

    ``predict_manual(feature_values)`` accepts a complete, validated set of
    the 15 public feature fields. ``predict_historical(driver_id, race_id)``
    recreates the fields from M1 raw data with strict pre-race filtering.
    Both return JSON-serializable mappings and keep any historical finish data
    in ``actual_outcome`` rather than the model input.
    """

    def __init__(self, artifacts_dir: str | Path | None = None, feature_engineer: Milestone1FeatureEngineer | None = None) -> None:
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else _project_root() / "milestone3" / "artifacts"
        self.feature_engineer = feature_engineer or Milestone1FeatureEngineer()
        self._model = None
        self._imputer = None
        self._metadata: dict[str, Any] | None = None
        self._feature_spec: dict[str, Any] | None = None

    def _load_artifacts(self) -> None:
        if self._model is not None:
            return
        required = ("podium_model.joblib", "preprocessing.joblib", "model_metadata.json", "feature_spec.json")
        missing = [name for name in required if not (self.artifacts_dir / name).is_file()]
        if missing:
            raise ArtifactLoadError(f"Missing prediction artifact(s): {', '.join(missing)}")
        try:
            import joblib
            with (self.artifacts_dir / "model_metadata.json").open(encoding="utf-8") as file:
                metadata = json.load(file)
            with (self.artifacts_dir / "feature_spec.json").open(encoding="utf-8") as file:
                feature_spec = json.load(file)
            model = joblib.load(self.artifacts_dir / "podium_model.joblib")
            preprocessing = joblib.load(self.artifacts_dir / "preprocessing.joblib")
        except Exception as exc:  # do not disclose local paths beyond artifact names
            raise ArtifactLoadError("Unable to load the saved M1 prediction artifacts") from exc
        if tuple(metadata.get("feature_order", ())) != FEATURE_ORDER:
            raise ArtifactLoadError("Saved model metadata feature order is incompatible with M1")
        if metadata.get("model_name") != "LightGBM":
            raise ArtifactLoadError("Saved model metadata does not describe the required LightGBM model")
        imputer = preprocessing.get("imputer") if isinstance(preprocessing, Mapping) else preprocessing
        if not hasattr(model, "predict_proba") or not hasattr(imputer, "transform"):
            raise ArtifactLoadError("Saved M1 artifacts do not provide prediction and imputation interfaces")
        self._model, self._imputer = model, imputer
        self._metadata, self._feature_spec = metadata, feature_spec

    @property
    def feature_order(self) -> tuple[str, ...]:
        return FEATURE_ORDER

    @property
    def threshold(self) -> float:
        self._load_artifacts()
        assert self._metadata is not None
        return float(self._metadata["decision_threshold"])

    def manual_feature_spec(self) -> list[dict[str, Any]]:
        """Return a UI copy of saved defaults and bounds with runtime input types."""
        self._load_artifacts()
        assert self._feature_spec is not None
        fields = []
        for saved in self._feature_spec["features"]:
            field = dict(saved)
            name = field["name"]
            field["label"], field["unit"] = _FIELD_DISPLAY[name]
            if name in POINTS_FEATURES:
                field["input_type"] = "number"
            kind = "an integer" if field["input_type"] == "integer" else "a number"
            field["validation_message"] = (
                f"{name} requires {kind} between {field['minimum']} and {field['maximum']}."
            )
            fields.append(field)
        return fields

    def predict_manual(self, feature_values: Mapping[str, Any]) -> dict[str, Any]:
        self._load_artifacts()
        assert self._feature_spec is not None
        try:
            validated = validate_manual_features(feature_values, self._feature_spec)
        except FeatureEngineeringError as exc:
            raise PredictionInputError(str(exc)) from exc
        provenance = {feature: "validated manual input" for feature in FEATURE_ORDER}
        return self._predict(validated, provenance=provenance, actual_outcome=None, selection={"mode": "manual"})

    def predict_historical(self, *, driver_id: int, race_id: int) -> dict[str, Any]:
        self._load_artifacts()
        try:
            historical = self.feature_engineer.build_historical(driver_id=driver_id, race_id=race_id)
        except FeatureEngineeringError as exc:
            raise PredictionInputError(str(exc)) from exc
        return self._predict(historical.features, provenance=historical.provenance,
                             actual_outcome=historical.actual_outcome,
                             selection={"mode": "historical", **historical.selection})

    def _predict(self, feature_values: Mapping[str, float | int], *, provenance: Mapping[str, str], actual_outcome: Mapping[str, Any] | None, selection: Mapping[str, Any]) -> dict[str, Any]:
        self._load_artifacts()
        assert self._model is not None and self._imputer is not None and self._metadata is not None
        if set(feature_values) != set(FEATURE_ORDER):
            raise PredictionInputError("Prediction values must contain exactly the saved M1 feature set")
        try:
            import pandas as pd
            matrix = pd.DataFrame([[feature_values[name] for name in FEATURE_ORDER]], columns=list(FEATURE_ORDER))
            # The metadata explicitly says the retained scaler is not used by
            # LightGBM. Only the original saved median imputer is applied.
            imputed = self._imputer.transform(matrix)
            probabilities = self._model.predict_proba(imputed)[0]
            classes = list(self._model.classes_)
            positive_index = classes.index(self._metadata["positive_class"])
            probability = float(probabilities[positive_index])
        except Exception as exc:
            raise PredictionError("Saved M1 model inference failed") from exc
        threshold = float(self._metadata["decision_threshold"])
        predicted_positive = probability >= threshold
        return {
            "execution_status": "success",
            "model_name": self._metadata["model_name"],
            "probability": probability,
            "predicted_class": int(predicted_positive),
            "predicted_label": "Podium Finish" if predicted_positive else "No Podium Finish",
            "threshold": threshold,
            "feature_order": list(FEATURE_ORDER),
            "feature_values": {name: feature_values[name] for name in FEATURE_ORDER},
            "model_input_values": {
                name: float(imputed[0, index]) for index, name in enumerate(FEATURE_ORDER)
            },
            "feature_provenance": {name: provenance[name] for name in FEATURE_ORDER},
            "selection": dict(selection),
            "actual_outcome": dict(actual_outcome) if actual_outcome is not None else None,
        }


def predict_podium_historical(driver_id: int, race_id: int) -> dict[str, Any]:
    """Small integration helper for Member 4's prediction view."""
    return PodiumPredictionService().predict_historical(driver_id=driver_id, race_id=race_id)
