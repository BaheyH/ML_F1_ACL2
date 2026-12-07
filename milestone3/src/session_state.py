"""Conversation state, clarification state, and entity-cache helpers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from milestone3.member1.intent_specs import BY_NAME, EXTRA_REQUIRED

SLOT_DISPLAY_NAMES: dict[str, str] = {
    "driver_id": "Driver",
    "driver_a_id": "Driver A",
    "driver_b_id": "Driver B",
    "constructor_id": "Constructor",
    "circuit_id": "Circuit",
    "race_id": "Race",
    "year": "Season",
    "start_year": "Start Year",
    "end_year": "End Year",
}

SLOT_COLORS: dict[str, str] = {
    "driver_id": "#A855F7",
    "driver_a_id": "#A855F7",
    "driver_b_id": "#C084FC",
    "constructor_id": "#F59E0B",
    "circuit_id": "#38BDF8",
    "race_id": "#E10600",
    "year": "#94A3B8",
    "start_year": "#94A3B8",
    "end_year": "#94A3B8",
}


class EntityLabelIndex:
    """Resolve canonical Member 2 IDs into human-readable display labels."""

    def __init__(
        self,
        *,
        drivers: Mapping[int, str] | None = None,
        constructors: Mapping[int, str] | None = None,
        circuits: Mapping[int, str] | None = None,
        races: Mapping[int, dict[str, Any]] | None = None,
    ) -> None:
        self._drivers = dict(drivers) if drivers is not None else None
        self._constructors = dict(constructors) if constructors is not None else None
        self._circuits = dict(circuits) if circuits is not None else None
        self._races = dict(races) if races is not None else None

    def _ensure_loaded(self) -> None:
        if (
            self._drivers is not None
            and self._constructors is not None
            and self._circuits is not None
            and self._races is not None
        ):
            return
        from milestone3.member1.entities import F1Entities

        store = F1Entities()
        if self._drivers is None:
            self._drivers = {
                int(row["driverId"]): f"{row['forename']} {row['surname']}".strip()
                for row in store.drivers
            }
        if self._constructors is None:
            self._constructors = {
                int(row["constructorId"]): str(row["name"])
                for row in store.constructors
            }
        if self._circuits is None:
            self._circuits = {
                int(row["circuitId"]): (
                    f"{row['name']} ({row['location']})"
                    if row.get("location")
                    else str(row["name"])
                )
                for row in store.circuits
            }
        if self._races is None:
            self._races = {
                int(row["raceId"]): {
                    "race_id": int(row["raceId"]),
                    "name": str(row["name"]),
                    "year": int(row["year"]),
                    "circuit_id": int(row["circuitId"]),
                    "round": int(row["round"]) if str(row.get("round", "")).isdigit() else None,
                    "date": str(row.get("date") or ""),
                }
                for row in store.races
            }

    def driver_name(self, driver_id: int) -> str | None:
        self._ensure_loaded()
        assert self._drivers is not None
        return self._drivers.get(int(driver_id))

    def constructor_name(self, constructor_id: int) -> str | None:
        self._ensure_loaded()
        assert self._constructors is not None
        return self._constructors.get(int(constructor_id))

    def circuit_name(self, circuit_id: int) -> str | None:
        self._ensure_loaded()
        assert self._circuits is not None
        return self._circuits.get(int(circuit_id))

    def race_info(self, race_id: int) -> dict[str, Any] | None:
        self._ensure_loaded()
        assert self._races is not None
        info = self._races.get(int(race_id))
        return dict(info) if info is not None else None

    def races_by_circuit_year(self, circuit_id: int, year: int) -> list[dict[str, Any]]:
        self._ensure_loaded()
        assert self._races is not None
        return [
            dict(info)
            for info in self._races.values()
            if info.get("circuit_id") == int(circuit_id) and info.get("year") == int(year)
        ]

    def lookup_unique_race(self, circuit_id: int, year: int) -> int | None:
        matches = self.races_by_circuit_year(circuit_id, year)
        if len(matches) == 1:
            return int(matches[0]["race_id"])
        return None

    def format_slot(self, slot_key: str, value: Any) -> str:
        if value is None:
            return "-"
        if slot_key in ("year", "start_year", "end_year"):
            return str(value)
        try:
            numeric_id = int(value)
        except (TypeError, ValueError):
            return str(value)

        if slot_key in ("driver_id", "driver_a_id", "driver_b_id"):
            name = self.driver_name(numeric_id)
            return f"{name} (#{numeric_id})" if name else f"Driver #{numeric_id}"
        if slot_key == "constructor_id":
            name = self.constructor_name(numeric_id)
            return f"{name} (#{numeric_id})" if name else f"Constructor #{numeric_id}"
        if slot_key == "circuit_id":
            name = self.circuit_name(numeric_id)
            return f"{name} (#{numeric_id})" if name else f"Circuit #{numeric_id}"
        if slot_key == "race_id":
            info = self.race_info(numeric_id)
            if info is not None:
                return f"{info['year']} {info['name']} (#{numeric_id})"
            return f"Race #{numeric_id}"
        return str(value)

    def format_entities(self, entities: Mapping[str, Any]) -> dict[str, str]:
        return {key: self.format_slot(key, val) for key, val in entities.items()}


@dataclass
class EntityCache:
    """Active resolved intent, metric, and entity slots across conversation turns."""

    intent: str | None = None
    metric: str | None = None
    entities: dict[str, Any] = field(default_factory=dict)
    updated_slots: tuple[str, ...] = ()
    retained_slots: tuple[str, ...] = ()
    status: str = "empty"
    last_note: str = ""

    def as_previous(self) -> dict[str, Any] | None:
        if not self.intent:
            return None
        return {
            "intent": self.intent,
            "metric": self.metric,
            "entities": dict(self.entities),
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "metric": self.metric,
            "entities": dict(self.entities),
            "updated_slots": list(self.updated_slots),
            "retained_slots": list(self.retained_slots),
            "status": self.status,
            "last_note": self.last_note,
        }


@dataclass
class PendingClarification:
    """State captured while waiting for a user to resolve intent, metric, or entities."""

    original_question: str
    status: str
    intent: str | None
    metric: str | None
    entities: dict[str, Any] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    ambiguous: list[dict[str, Any]] = field(default_factory=list)
    prompt: str = ""
    classification: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationSession:
    """Complete Member 4 state container for one interactive chat session."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    cache: EntityCache = field(default_factory=EntityCache)
    pending_clarification: PendingClarification | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    turn_counter: int = 0

    def next_turn_id(self) -> int:
        self.turn_counter += 1
        return self.turn_counter

    def record_ready(
        self,
        intent: str,
        metric: str,
        entities: Mapping[str, Any],
        *,
        note: str = "Cache updated from resolved turn",
    ) -> None:
        new_entities = dict(entities)
        prior_entities = self.cache.entities
        same_intent = self.cache.intent == intent

        updated: list[str] = []
        retained: list[str] = []
        for key, value in new_entities.items():
            if same_intent and key in prior_entities and prior_entities[key] == value:
                retained.append(key)
            else:
                updated.append(key)

        self.cache = EntityCache(
            intent=intent,
            metric=metric,
            entities=new_entities,
            updated_slots=tuple(updated),
            retained_slots=tuple(retained),
            status="updated",
            last_note=note,
        )
        self.pending_clarification = None

    def preserve_cache(self, reason: str) -> None:
        """Retain the current ready cache untouched across refusals or clarifications."""
        has_state = bool(self.cache.intent or self.cache.entities)
        self.cache.status = "preserved" if has_state else "empty"
        self.cache.updated_slots = ()
        self.cache.retained_slots = tuple(self.cache.entities.keys())
        self.cache.last_note = reason

    def set_pending_clarification(
        self,
        question: str,
        parsed: Mapping[str, Any],
    ) -> PendingClarification:
        self.preserve_cache("Awaiting clarification")
        pending = PendingClarification(
            original_question=question,
            status=str(parsed.get("status") or "clarify_entities"),
            intent=parsed.get("intent"),
            metric=parsed.get("metric"),
            entities=dict(parsed.get("entities") or {}),
            missing=list(parsed.get("missing") or []),
            ambiguous=[dict(item) for item in (parsed.get("ambiguous") or [])],
            prompt=str(parsed.get("prompt") or ""),
            classification=dict(parsed.get("classification") or {}),
        )
        self.pending_clarification = pending
        return pending

    def clear_pending_clarification(self) -> None:
        self.pending_clarification = None

    def reset_cache(self) -> None:
        self.cache = EntityCache(status="cleared", last_note="Cache cleared by user")
        self.pending_clarification = None

    def clear_history(self) -> None:
        self.history.clear()
        self.turn_counter = 0
        self.pending_clarification = None


def _compute_missing_slots(
    intent: str | None,
    metric: str | None,
    entities: Mapping[str, Any],
) -> list[str]:
    if not intent or intent not in BY_NAME:
        return []
    required = list(BY_NAME[intent].required)
    if metric:
        required.extend(EXTRA_REQUIRED.get((intent, metric), ()))
    return [slot for slot in dict.fromkeys(required) if slot not in entities]


def _remove_first_ambiguity(
    ambiguous: list[dict[str, Any]],
    *,
    entry_types: Sequence[str],
    ambiguity_name: str | None = None,
) -> list[dict[str, Any]]:
    removed = False
    remaining: list[dict[str, Any]] = []
    for item in ambiguous:
        if (
            not removed
            and item.get("type") in entry_types
            and (ambiguity_name is None or item.get("name") == ambiguity_name)
        ):
            removed = True
            continue
        remaining.append(dict(item))
    return remaining


def _clarification_prompt(
    intent: str | None,
    metric: str | None,
    missing: Sequence[str],
    ambiguous: Sequence[Mapping[str, Any]],
) -> str:
    if not intent:
        return "Could you rephrase your Formula 1 question?"
    if not metric:
        return "Which statistic would you like (e.g., wins, podiums, points)?"
    if ambiguous:
        names = ", ".join(str(item.get("name") or item.get("type") or "entity") for item in ambiguous)
        return f"Please clarify {names}."
    if missing:
        labels = ", ".join(SLOT_DISPLAY_NAMES.get(slot, slot) for slot in missing)
        return f"Please provide {labels}."
    return ""


def resolve_clarification_choice(
    pending: PendingClarification,
    choice: Mapping[str, Any],
    label_index: EntityLabelIndex | None = None,
) -> dict[str, Any]:
    """Apply one explicit UI clarification choice and return a Member-1-compatible parse."""
    intent = pending.intent
    metric = pending.metric
    entities = dict(pending.entities)
    ambiguous = [dict(item) for item in pending.ambiguous]
    kind = str(choice.get("kind") or "")

    if kind == "metric":
        metric = str(choice["value"])
    elif kind == "entity":
        entity_type = str(choice["entity_type"])
        entity_id = int(choice["id"])
        ambiguity_name = choice.get("ambiguity_name")

        if entity_type == "driver":
            if intent == "head_to_head":
                slot = choice.get("slot")
                if slot in ("driver_a_id", "driver_b_id"):
                    entities[str(slot)] = entity_id
                elif "driver_a_id" not in entities:
                    entities["driver_a_id"] = entity_id
                elif "driver_b_id" not in entities:
                    entities["driver_b_id"] = entity_id
                else:
                    entities["driver_id"] = entity_id
                if "driver_a_id" in entities and "driver_b_id" in entities:
                    entities.pop("driver_id", None)
            else:
                entities["driver_id"] = entity_id
        elif entity_type == "constructor":
            entities["constructor_id"] = entity_id
        elif entity_type == "circuit":
            entities["circuit_id"] = entity_id
            if "year" in entities and label_index is not None:
                unique_race = label_index.lookup_unique_race(entity_id, int(entities["year"]))
                if unique_race is not None:
                    entities["race_id"] = unique_race
        elif entity_type == "race":
            entities["race_id"] = entity_id
            if label_index is not None:
                info = label_index.race_info(entity_id)
                if info is not None:
                    entities.setdefault("year", info["year"])
                    entities.setdefault("circuit_id", info["circuit_id"])

        ambiguous = _remove_first_ambiguity(
            ambiguous,
            entry_types=(entity_type,),
            ambiguity_name=str(ambiguity_name) if ambiguity_name is not None else None,
        )
    elif kind == "replace_driver":
        slot = str(choice["slot"])
        if slot not in ("driver_a_id", "driver_b_id"):
            raise ValueError(f"Unsupported head-to-head slot: {slot}")
        entities[slot] = int(choice["id"])
        entities.pop("driver_id", None)
        ambiguous = _remove_first_ambiguity(ambiguous, entry_types=("follow_up",))
    else:
        raise ValueError(f"Unsupported clarification choice kind: {kind!r}")

    missing = _compute_missing_slots(intent, metric, entities)
    if not intent:
        status = "clarify_intent"
    elif not metric:
        status = "clarify_metric"
    elif missing or ambiguous:
        status = "clarify_entities"
    else:
        status = "ready"

    return {
        "status": status,
        "intent": intent,
        "metric": metric,
        "entities": entities,
        "missing": missing,
        "ambiguous": ambiguous,
        "needs_clarification": bool(missing or ambiguous),
        "classification": dict(pending.classification),
        "prompt": _clarification_prompt(intent, metric, missing, ambiguous),
    }


def build_clarification_options(
    pending: PendingClarification,
    label_index: EntityLabelIndex,
) -> list[dict[str, Any]]:
    """Build clickable button specifications for a clarification turn without guessing."""
    options: list[dict[str, Any]] = []

    if pending.status == "clarify_metric" and pending.intent in BY_NAME:
        for metric_name in BY_NAME[pending.intent].metrics:
            options.append(
                {
                    "kind": "metric",
                    "value": metric_name,
                    "label": metric_name.replace("_", " ").title(),
                }
            )
        return options

    for item in pending.ambiguous:
        item_type = str(item.get("type") or "")
        if item_type in {"driver", "constructor", "circuit", "race"} and item.get("options"):
            for opt in item["options"]:
                opt_id = int(opt["id"])
                opt_name = str(opt["name"])
                options.append(
                    {
                        "kind": "entity",
                        "entity_type": item_type,
                        "id": opt_id,
                        "name": opt_name,
                        "ambiguity_name": item.get("name"),
                        "label": f"{opt_name} (#{opt_id})",
                    }
                )
        elif item_type == "follow_up":
            new_driver_id = pending.entities.get("driver_id")
            driver_a_id = pending.entities.get("driver_a_id")
            driver_b_id = pending.entities.get("driver_b_id")
            if new_driver_id is not None and driver_a_id is not None and driver_b_id is not None:
                new_name = label_index.driver_name(int(new_driver_id)) or f"Driver #{new_driver_id}"
                name_a = label_index.driver_name(int(driver_a_id)) or f"Driver #{driver_a_id}"
                name_b = label_index.driver_name(int(driver_b_id)) or f"Driver #{driver_b_id}"
                options.append(
                    {
                        "kind": "replace_driver",
                        "slot": "driver_a_id",
                        "id": int(new_driver_id),
                        "label": f"Replace {name_a} with {new_name}",
                    }
                )
                options.append(
                    {
                        "kind": "replace_driver",
                        "slot": "driver_b_id",
                        "id": int(new_driver_id),
                        "label": f"Replace {name_b} with {new_name}",
                    }
                )
    return options
