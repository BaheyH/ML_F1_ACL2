"""Leakage-safe recreation of Milestone 1 pre-race features.

The implementation reads the versioned M1 raw CSVs. Completed history uses
the notebook's canonical Result rows and an earlier-date cutoff. Target
entries are selected using pre-race inputs only.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


FEATURE_ORDER: tuple[str, ...] = (
    "grid", "qual_position_imputed", "grid_penalty", "qual_missing",
    "is_front_row", "driver_age", "driver_season_pts_before",
    "driver_season_podiums_before", "driver_season_races_before",
    "constructor_season_pts_before", "constructor_season_races_before",
    "driver_form_podiums_last5", "constructor_form_podiums_last10",
    "driver_career_starts", "is_home_race",
)
POINTS_FEATURES = frozenset({"driver_season_pts_before", "constructor_season_pts_before"})

NATIONALITY_TO_COUNTRY: dict[str, str] = {
    "American": "USA", "American-Italian": "USA", "Argentine": "Argentina",
    "Argentine-Italian": "Argentina", "Argentinian ": "Argentina", "Australian": "Australia",
    "Austrian": "Austria", "Belgian": "Belgium", "Brazilian": "Brazil", "British": "UK",
    "Canadian": "Canada", "Chilean": "Chile", "Chinese": "China", "Colombian": "Colombia",
    "Czech": "Czech Republic", "Danish": "Denmark", "Dutch": "Netherlands",
    "East German": "Germany", "Finnish": "Finland", "French": "France", "German": "Germany",
    "Hungarian": "Hungary", "Indian": "India", "Indonesian": "Indonesia", "Irish": "Ireland",
    "Italian": "Italy", "Japanese": "Japan", "Liechtensteiner": "Liechtenstein",
    "Malaysian": "Malaysia", "Mexican": "Mexico", "Monegasque": "Monaco",
    "New Zealander": "New Zealand", "Polish": "Poland", "Portuguese": "Portugal",
    "Rhodesian": "Rhodesia", "Russian": "Russia", "South African": "South Africa",
    "Spanish": "Spain", "Swedish": "Sweden", "Swiss": "Switzerland", "Thai": "Thailand",
    "Uruguayan": "Uruguay", "Venezuelan": "Venezuela",
}


class FeatureEngineeringError(ValueError):
    """Raised when a historical selection or manual feature input is invalid."""


@dataclass(frozen=True)
class HistoricalFeatureSet:
    features: dict[str, float | int]
    provenance: dict[str, str]
    selection: dict[str, Any]
    actual_outcome: dict[str, Any]


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


class Milestone1FeatureEngineer:
    """Build M1's 15 model inputs without using the target race outcome."""

    def __init__(self, raw_data_dir: str | Path | None = None) -> None:
        self.raw_data_dir = Path(raw_data_dir) if raw_data_dir else _project_root() / "milestone1" / "data" / "raw"
        self._prepared = None
        self._qualifying = None
        self._target_entries = None

    def _load(self) -> None:
        if self._prepared is not None:
            return
        try:
            import pandas as pd
        except ImportError as exc:  # pragma: no cover
            raise FeatureEngineeringError("pandas is required for historical feature engineering") from exc
        required = ("results.csv", "races.csv", "drivers.csv", "circuits.csv", "qualifying.csv")
        absent = [name for name in required if not (self.raw_data_dir / name).is_file()]
        if absent:
            raise FeatureEngineeringError(f"Missing Milestone 1 raw data files: {', '.join(absent)}")
        results = pd.read_csv(self.raw_data_dir / "results.csv", na_values="\\N")
        races = pd.read_csv(self.raw_data_dir / "races.csv", na_values="\\N")
        drivers = pd.read_csv(self.raw_data_dir / "drivers.csv", na_values="\\N")
        circuits = pd.read_csv(self.raw_data_dir / "circuits.csv", na_values="\\N")
        qualifying = pd.read_csv(self.raw_data_dir / "qualifying.csv", na_values="\\N")
        for frame, columns in ((results, ("raceId", "driverId", "constructorId", "grid", "positionOrder", "points")),
                               (races, ("raceId", "year", "round", "circuitId"))):
            for column in columns:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
        races["date"] = pd.to_datetime(races["date"], errors="coerce")
        drivers["dob"] = pd.to_datetime(drivers["dob"], errors="coerce")
        results["_source_order"] = range(len(results))
        results["_started_car"] = (results["grid"] > 0).astype(int)
        canonical = results.sort_values(
            ["raceId", "driverId", "_started_car", "positionOrder", "_source_order"],
            ascending=[True, True, False, True, True], kind="mergesort",
        ).drop_duplicates(["raceId", "driverId"], keep="first").copy()
        def add_context(entries):
            frame = (entries.merge(races[["raceId", "year", "round", "circuitId", "date", "name"]], on="raceId", how="inner")
                     .merge(drivers[["driverId", "dob", "nationality"]], on="driverId", how="left")
                     .merge(circuits[["circuitId", "country"]], on="circuitId", how="left"))
            frame["country"] = frame["country"].replace({"United States": "USA"})
            return frame

        # Grid and constructor are the only Result fields used as target inputs.
        # Use the unranked entries, with identical inputs collapsed.
        self._target_entries = add_context(results[["raceId", "driverId", "grid", "constructorId"]].drop_duplicates())
        prepared = add_context(canonical)
        prepared["is_podium"] = (prepared["positionOrder"] <= 3).astype(int)
        self._prepared = prepared.sort_values(["date", "round", "raceId", "_source_order"], kind="mergesort").reset_index(drop=True)
        qualifying["position"] = pd.to_numeric(qualifying["position"], errors="coerce")
        self._qualifying = qualifying.drop_duplicates(["raceId", "driverId"], keep="first")[["raceId", "driverId", "position"]]

    def build_historical(self, *, driver_id: int, race_id: int) -> HistoricalFeatureSet:
        """Build a feature record from facts available before this race began."""
        if isinstance(driver_id, bool) or not isinstance(driver_id, int) or driver_id <= 0:
            raise FeatureEngineeringError("driver_id must be a positive integer")
        if isinstance(race_id, bool) or not isinstance(race_id, int) or race_id <= 0:
            raise FeatureEngineeringError("race_id must be a positive integer")
        self._load()
        assert self._prepared is not None and self._qualifying is not None and self._target_entries is not None
        import pandas as pd
        entries = self._target_entries
        selected = entries[(entries["driverId"] == driver_id) & (entries["raceId"] == race_id)]
        if selected.empty:
            raise FeatureEngineeringError("No entry exists for the requested driver_id and race_id")
        if len(selected) > 1:
            raise FeatureEngineeringError(
                "Historical race entry is ambiguous: multiple grid or constructor values. "
                "Use manual prediction with confirmed pre-race inputs."
            )
        target = selected.iloc[0]
        if pd.isna(target["date"]):
            raise FeatureEngineeringError("Selected race has no usable date")
        earlier = self._prepared[self._prepared["date"] < target["date"]]
        driver_history = earlier[earlier["driverId"] == driver_id]
        driver_season = driver_history[driver_history["year"] == target["year"]]
        constructor_history = earlier[earlier["constructorId"] == target["constructorId"]]
        constructor_season = constructor_history[constructor_history["year"] == target["year"]]
        constructor_events = (constructor_history.groupby(["raceId", "constructorId", "date", "round"], as_index=False)["is_podium"]
                              .mean().sort_values(["date", "round", "raceId"], kind="mergesort"))
        driver_recent = driver_history.sort_values(["date", "round", "raceId"], kind="mergesort").tail(5)
        constructor_recent = constructor_events.tail(10)
        qualifying = self._qualifying[(self._qualifying["raceId"] == race_id) & (self._qualifying["driverId"] == driver_id)]
        qual_position = None if qualifying.empty else qualifying.iloc[0]["position"]
        qual_missing = int(qual_position is None or pd.isna(qual_position))
        grid = float(target["grid"])
        qual_imputed = grid if qual_missing else float(qual_position)
        if pd.isna(target["dob"]):
            raise FeatureEngineeringError("Selected driver has no usable date of birth")
        def total(frame, column: str) -> float:
            return float(frame[column].sum()) if not frame.empty else 0.0
        features: dict[str, float | int] = {
            "grid": grid, "qual_position_imputed": qual_imputed, "grid_penalty": grid - qual_imputed,
            "qual_missing": qual_missing, "is_front_row": int(grid in (1.0, 2.0)),
            "driver_age": float((target["date"] - target["dob"]).days / 365.25),
            "driver_season_pts_before": total(driver_season, "points"),
            "driver_season_podiums_before": int(total(driver_season, "is_podium")),
            "driver_season_races_before": int(len(driver_season)),
            "constructor_season_pts_before": total(constructor_season, "points"),
            "constructor_season_races_before": int(constructor_season["raceId"].nunique()),
            "driver_form_podiums_last5": float(driver_recent["is_podium"].mean()) if not driver_recent.empty else 0.0,
            "constructor_form_podiums_last10": float(constructor_recent["is_podium"].mean()) if not constructor_recent.empty else 0.0,
            "driver_career_starts": int(len(driver_history)),
            "is_home_race": int(NATIONALITY_TO_COUNTRY.get(target["nationality"]) == target["country"]),
        }
        features = {name: features[name] for name in FEATURE_ORDER}
        provenance = {
            "grid": "target Result.grid", "qual_position_imputed": "target Qualifying.position or target grid fallback",
            "grid_penalty": "target grid minus M1 qualifying fallback", "qual_missing": "target qualifying availability",
            "is_front_row": "target grid is 1 or 2", "driver_age": "target race date minus date of birth / 365.25",
            "driver_season_pts_before": "canonical driver points before target date in season",
            "driver_season_podiums_before": "canonical driver podiums before target date in season",
            "driver_season_races_before": "canonical driver races before target date in season",
            "constructor_season_pts_before": "canonical constructor points before target date in season",
            "constructor_season_races_before": "distinct constructor races before target date in season",
            "driver_form_podiums_last5": "last five canonical driver races before target date",
            "constructor_form_podiums_last10": "last ten race-level constructor events before target date",
            "driver_career_starts": "canonical driver results before target date",
            "is_home_race": "M1 nationality-to-country map against target circuit country",
        }
        # The notebook's canonical finish is for display only.
        outcome = self._prepared.loc[
            (self._prepared["driverId"] == driver_id) & (self._prepared["raceId"] == race_id)
        ].iloc[0]
        return HistoricalFeatureSet(
            features=features, provenance=provenance,
            selection={"driver_id": driver_id, "race_id": race_id, "race_date": target["date"].date().isoformat(),
                       "year": int(target["year"]), "constructor_id": int(target["constructorId"]),
                       "circuit_id": int(target["circuitId"])},
            actual_outcome={"is_podium": int(outcome["is_podium"]), "position_order": int(outcome["positionOrder"]),
                            "points": float(outcome["points"])})


def validate_manual_features(values: Mapping[str, Any], feature_spec: Mapping[str, Any]) -> dict[str, float | int]:
    """Validate a complete manual feature payload against the artifact spec."""
    if not isinstance(values, Mapping):
        raise FeatureEngineeringError("Manual feature values must be a mapping")
    specs = {item["name"]: item for item in feature_spec.get("features", [])}
    if tuple(specs) != FEATURE_ORDER:
        raise FeatureEngineeringError("Artifact feature_spec does not match the M1 feature order")
    missing = [name for name in FEATURE_ORDER if name not in values or values[name] is None]
    unexpected = sorted(set(values) - set(FEATURE_ORDER))
    if missing:
        raise FeatureEngineeringError(f"Missing manual feature values: {', '.join(missing)}")
    if unexpected:
        raise FeatureEngineeringError(f"Unexpected manual feature values: {', '.join(unexpected)}")
    import math
    validated: dict[str, float | int] = {}
    for name in FEATURE_ORDER:
        value, spec = values[name], specs[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise FeatureEngineeringError(f"{name} must be a finite numeric value")
        numeric = float(value)
        if numeric < float(spec["minimum"]) or numeric > float(spec["maximum"]):
            raise FeatureEngineeringError(f"{name} must be between {spec['minimum']} and {spec['maximum']}")
        # The exported UI hints say integer, but MS1 used fractional shared-drive points.
        integer = spec["input_type"] == "integer" and name not in POINTS_FEATURES
        if integer and not numeric.is_integer():
            raise FeatureEngineeringError(f"{name} must be an integer")
        validated[name] = int(numeric) if integer else numeric
    return validated
