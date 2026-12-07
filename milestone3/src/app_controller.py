"""UI-agnostic Member 4 pipeline orchestration and prediction helpers."""

from __future__ import annotations

import csv
import html
import math
import re
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.error import HTTPError

from milestone3.member1.intent_specs import BY_NAME
from milestone3.member1.rule_classifier import detect_metric
from milestone3.src.graph_visualization import build_trace_tables
from milestone3.src.grounded_answer import (
    Comparison,
    GroundingContext,
    ModelResponse,
    compare_models,
)
from milestone3.src.llm_models import DEFAULT_MODEL_IDS, GROQ_MODEL_IDS
from milestone3.src.pre_race_features import FEATURE_ORDER
from milestone3.src.prediction import PredictionError, PredictionInputError
from milestone3.src.retrieval_engine import RetrievalEngine
from milestone3.src.retrieval_trace import grounding_payload, retrieval_trace
from milestone3.src.session_state import (
    ConversationSession,
    EntityCache,
    EntityLabelIndex,
    PendingClarification,
    build_clarification_options,
    resolve_clarification_choice,
)
from milestone3.src.tracing import TurnLogger

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "milestone1" / "data" / "raw"

UI_MODEL_IDS: tuple[str, ...] = (
    "liquid/lfm-3-1.7b:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3.5-lightning:free",
)

UI_MODELS_BY_PROVIDER: dict[str, tuple[str, ...]] = {
    "groq": GROQ_MODEL_IDS,
    "openrouter": UI_MODEL_IDS,
}

MODEL_DISPLAY_NAMES: dict[str, str] = {
    "openai/gpt-oss-120b": "OpenAI GPT-OSS 120B",
    "openai/gpt-oss-20b": "OpenAI GPT-OSS 20B",
    "qwen/qwen3.8-27b": "Qwen 3.8 27B",
    "liquid/lfm-3-1.7b:free": "Liquid LFM3 1.7B",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free": "NVIDIA Nemotron 3 Nano 30B",
    "nvidia/nemotron-3.5-super-vl:free": "NVIDIA Nemotron 3.5 Super VL",
    "nvidia/nemotron-3.5-lightning:free": "NVIDIA Nemotron 3.5 Lightning",
    "baidu/ernie-5.5-flash-preview:free": "Baidu ERNIE 5.5 Flash",
    "nvidia/nemotron-3-ultra-550b-a55b:free": "NVIDIA Nemotron 3 Ultra",
}

MANUAL_PRESETS: dict[str, dict[str, int | float]] = {
    "Pole Sitter (Hot Form)": {
        "grid": 1,
        "qual_position_imputed": 1,
        "grid_penalty": 0,
        "qual_missing": 0,
        "is_front_row": 1,
        "driver_age": 27.5,
        "driver_season_pts_before": 195.0,
        "driver_season_podiums_before": 8,
        "driver_season_races_before": 10,
        "constructor_season_pts_before": 340.0,
        "constructor_season_races_before": 10,
        "driver_form_podiums_last5": 0.8,
        "constructor_form_podiums_last10": 0.75,
        "driver_career_starts": 140,
        "is_home_race": 0,
    },
    "Midfield Starter": {
        "grid": 9,
        "qual_position_imputed": 9,
        "grid_penalty": 0,
        "qual_missing": 0,
        "is_front_row": 0,
        "driver_age": 26.0,
        "driver_season_pts_before": 38.0,
        "driver_season_podiums_before": 0,
        "driver_season_races_before": 10,
        "constructor_season_pts_before": 74.0,
        "constructor_season_races_before": 10,
        "driver_form_podiums_last5": 0.0,
        "constructor_form_podiums_last10": 0.05,
        "driver_career_starts": 78,
        "is_home_race": 0,
    },
    "Backmarker Rookie": {
        "grid": 18,
        "qual_position_imputed": 18,
        "grid_penalty": 0,
        "qual_missing": 0,
        "is_front_row": 0,
        "driver_age": 21.2,
        "driver_season_pts_before": 2.0,
        "driver_season_podiums_before": 0,
        "driver_season_races_before": 8,
        "constructor_season_pts_before": 6.0,
        "constructor_season_races_before": 8,
        "driver_form_podiums_last5": 0.0,
        "constructor_form_podiums_last10": 0.0,
        "driver_career_starts": 8,
        "is_home_race": 0,
    },
}


class UnavailableAnswerClient:
    """Fallback AnswerClient used when OpenRouter credentials are not configured."""

    def complete(self, model_id: str, prompt: str) -> ModelResponse:
        del model_id, prompt
        raise RuntimeError("LLM API unavailable")


_TRANSIENT_HTTP_CODES = frozenset({429, 502, 503, 504})
_CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
_BOLD_SPAN_RE = re.compile(r"\*\*([^\n]+?)\*\*")


class RetryingAnswerClient:
    """Wrap an AnswerClient to retry transient rate-limit/gateway HTTP errors with progressive backoff."""

    def __init__(
        self,
        inner: Any,
        *,
        max_retries: int = 3,
        retry_delay_seconds: float = 2.0,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        self.max_retries = max(0, int(max_retries))
        self.retry_delay_seconds = max(0.0, float(retry_delay_seconds))
        self._sleep = sleep_fn

    def complete(self, model_id: str, prompt: str) -> ModelResponse:
        attempt = 0
        while True:
            try:
                return self._inner.complete(model_id, prompt)
            except HTTPError as exc:
                if exc.code not in _TRANSIENT_HTTP_CODES or attempt >= self.max_retries:
                    raise
                attempt += 1
                self._sleep(self.retry_delay_seconds * attempt)


_INLINE_TOKEN_RE = re.compile(r"(`[^`\n]+`|\*\*[^\n]+?\*\*)")


def _highlight_plain_segment(segment: str, pattern: re.Pattern[str] | None) -> str:
    if not segment or pattern is None:
        return segment
    return pattern.sub(lambda m: f'<span class="px-fact-hit">{m.group(0)}</span>', segment)


def extract_verified_fact_tokens(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Extract display-safe verified numbers and labels from retrieved Neo4j rows."""
    tokens: list[str] = []
    seen: set[str] = set()

    def _push(raw: str) -> None:
        clean = raw.strip()
        if not clean or clean in seen:
            return
        seen.add(clean)
        tokens.append(clean)

    for row in rows:
        if not isinstance(row, Mapping):
            continue
        for key, value in row.items():
            key_str = str(key)
            if key_str == "id" or key_str.endswith("_id") or value is None or isinstance(value, bool):
                continue
            if isinstance(value, int):
                _push(str(value))
            elif isinstance(value, float):
                if math.isfinite(value):
                    _push(str(int(value)) if value.is_integer() else f"{value:g}")
            elif isinstance(value, str):
                text_val = value.strip()
                if len(text_val) >= 3:
                    _push(text_val)
                    if key_str.endswith("_name"):
                        parts = text_val.split()
                        if len(parts) >= 2 and len(parts[-1]) >= 4:
                            _push(parts[-1])
            if len(tokens) >= 24:
                return tokens
    return tokens


def format_answer_html(
    text: str,
    *,
    verified_tokens: Sequence[str] | None = None,
) -> str:
    """Escape raw HTML first, optionally highlight verified facts, then render markdown spans."""
    escaped = html.escape(text)
    pattern: re.Pattern[str] | None = None
    if verified_tokens:
        esc_tokens = sorted(
            {
                html.escape(str(tok).strip())
                for tok in verified_tokens
                if str(tok).strip()
            },
            key=len,
            reverse=True,
        )
        if esc_tokens:
            pattern = re.compile(
                r"(?<!\w)(" + "|".join(re.escape(tok) for tok in esc_tokens) + r")(?!\w)"
            )

    rendered_parts: list[str] = []
    for part in _INLINE_TOKEN_RE.split(escaped):
        if not part:
            continue
        if len(part) >= 2 and part.startswith("`") and part.endswith("`"):
            inner = _highlight_plain_segment(part[1:-1], pattern)
            rendered_parts.append(
                f'<code style="background:#101322;padding:1px 5px;border:1px solid #343D5E;color:#7CF5C8;">{inner}</code>'
            )
        elif len(part) >= 4 and part.startswith("**") and part.endswith("**"):
            inner = _highlight_plain_segment(part[2:-2], pattern)
            rendered_parts.append(f'<strong style="color:#F4F6FB;">{inner}</strong>')
        else:
            rendered_parts.append(_highlight_plain_segment(part, pattern))

    return "".join(rendered_parts).replace("\n", "<br/>")


def format_model_label(model_id: str) -> str:
    friendly = MODEL_DISPLAY_NAMES.get(model_id)
    if friendly:
        return f"{friendly} ({model_id})"
    return model_id


def _normalize_text(text: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in text).split())


def _try_match_pending_option(
    pending: PendingClarification,
    message: str,
    label_index: EntityLabelIndex,
) -> dict[str, Any] | None:
    norm_msg = _normalize_text(message)
    if not norm_msg:
        return None

    options = build_clarification_options(pending, label_index)
    if pending.status == "clarify_metric" and pending.intent:
        detected = detect_metric(pending.intent, message)
        if detected:
            return {"kind": "metric", "value": detected, "label": detected.replace("_", " ").title()}
        for opt in options:
            if norm_msg in {_normalize_text(opt["value"]), _normalize_text(opt["label"])}:
                return opt

    for opt in options:
        if opt["kind"] == "entity":
            candidates = {
                _normalize_text(opt["name"]),
                str(opt["id"]),
                _normalize_text(opt["label"]),
            }
            if norm_msg in candidates:
                return opt
        elif opt["kind"] == "replace_driver":
            if norm_msg == _normalize_text(opt["label"]):
                return opt
    return None


def _readiness_rank(parsed: Mapping[str, Any]) -> tuple[int, int]:
    status = parsed.get("status")
    if status == "ready":
        return (4, 0)
    if status == "prediction_view":
        return (3, 0)
    if status == "clarify_entities":
        penalties = len(parsed.get("missing") or ()) + len(parsed.get("ambiguous") or ())
        return (2, -penalties)
    if status == "clarify_metric":
        return (1, 0)
    return (0, 0)


def _parse_with_pending_clarification(
    parser: Any,
    message: str,
    session: ConversationSession,
    label_index: EntityLabelIndex,
) -> dict[str, Any]:
    fresh = parser.parse(message, previous=session.cache.as_previous())
    if fresh.get("status") == "out_of_scope":
        return fresh

    pending = session.pending_clarification
    if pending is None:
        return fresh

    matched = _try_match_pending_option(pending, message, label_index)
    if matched is not None:
        return resolve_clarification_choice(pending, matched, label_index)

    # If the user started a distinct, completely ready query, honor it directly.
    if fresh.get("status") == "ready" and fresh.get("intent") != pending.intent:
        return fresh

    if pending.intent:
        pending_prev = {
            "intent": pending.intent,
            "metric": pending.metric,
            "entities": dict(pending.entities),
        }
        re_parsed = parser.parse(message, previous=pending_prev)
        if re_parsed.get("status") == "ready":
            return re_parsed

        combined_parsed = parser.parse(
            f"{pending.original_question} {message}",
            previous=session.cache.as_previous(),
        )
        if _readiness_rank(combined_parsed) > _readiness_rank(re_parsed) and (
            combined_parsed.get("intent") == pending.intent or combined_parsed.get("status") == "ready"
        ):
            return combined_parsed
        if _readiness_rank(re_parsed) >= _readiness_rank(fresh):
            return re_parsed
    return fresh


def _serialize_comparison(comparison: Comparison | None) -> list[dict[str, Any]]:
    if comparison is None:
        return []
    return [asdict(answer) for answer in comparison.answers]


def _serialize_parsed_entities(
    entities: Mapping[str, Any],
    label_index: EntityLabelIndex,
) -> dict[str, str]:
    return label_index.format_entities(entities)


def execute_parsed_turn(
    session: ConversationSession,
    *,
    question: str,
    parsed: Mapping[str, Any],
    classifier_mode: str,
    graph_client: Any,
    answer_client: Any,
    model_pair: tuple[str, str],
    prompt_style: str = "zero_shot",
    label_index: EntityLabelIndex | None = None,
    logger: TurnLogger | None = None,
) -> dict[str, Any]:
    """Execute retrieval, grounding, model comparison, cache update, and turn logging."""
    index = label_index or EntityLabelIndex()
    turn_id = session.next_turn_id()
    timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")

    retrieved = RetrievalEngine(graph_client).retrieve(parsed)
    status = str(retrieved.get("status") or parsed.get("status") or "error")
    intent = retrieved.get("intent") or parsed.get("intent")
    metric = retrieved.get("metric") or parsed.get("metric")
    entities = dict(parsed.get("entities") or {})

    trace: dict[str, Any] | None = None
    trace_tables: dict[str, Any] | None = None
    comparison: Comparison | None = None
    clarification_options: list[dict[str, Any]] = []
    prediction_handoff: dict[str, Any] | None = None
    fallback_message: str | None = None
    scope_text = ""

    if status == "out_of_scope" or intent == "out_of_scope":
        status = "out_of_scope"
        session.preserve_cache("Out-of-scope refusal")
        context = GroundingContext(**grounding_payload(question, parsed, retrieved))
        comparison = compare_models(context, model_pair, answer_client, style=prompt_style)
        fallback_message = comparison.answers[0].answer
        trace = None
        trace_tables = None
    elif status in {"clarify_intent", "clarify_metric", "clarify_entities"}:
        pending = session.set_pending_clarification(question, parsed)
        clarification_options = build_clarification_options(pending, index)
        fallback_message = str(parsed.get("prompt") or retrieved.get("message") or "")
    elif status == "prediction_view":
        session.preserve_cache("Routed to Prediction view")
        prediction_handoff = {
            key: entities[key]
            for key in ("driver_id", "race_id", "year", "circuit_id", "constructor_id")
            if key in entities
        }
        fallback_message = (
            "This request routes to the Milestone 1 Podium Prediction view."
        )
    elif status in {"success", "empty_result"}:
        session.record_ready(str(intent), str(metric), entities)
        trace = retrieval_trace(graph_client, parsed, retrieved)
        trace_tables = build_trace_tables(trace)
        payload = grounding_payload(question, parsed, retrieved)
        scope_text = str(payload.get("scope") or "")
        context = GroundingContext(**payload)
        comparison = compare_models(context, model_pair, answer_client, style=prompt_style)
        fallback_message = comparison.answers[0].answer
    else:
        session.preserve_cache(f"Preserved after {status}")
        fallback_message = str(retrieved.get("message") or parsed.get("prompt") or "Request could not be completed.")

    cache_snapshot = session.cache.snapshot()
    if logger is not None:
        logger.log_chat_turn(
            session_id=session.session_id,
            turn_id=turn_id,
            status=status,
            user_message=question,
            classifier_mode=classifier_mode,
            parsed=parsed,
            retrieved=retrieved,
            trace=trace,
            cache_snapshot=cache_snapshot,
            comparison=comparison,
            fallback_message=fallback_message,
            prompt_style=prompt_style,
        )

    turn_record: dict[str, Any] = {
        "turn_id": turn_id,
        "timestamp": timestamp,
        "question": question,
        "status": status,
        "classifier_mode": classifier_mode,
        "intent": intent,
        "metric": metric,
        "entities": entities,
        "entity_labels": _serialize_parsed_entities(entities, index),
        "cache_snapshot": cache_snapshot,
        "cache_labels": _serialize_parsed_entities(cache_snapshot["entities"], index),
        "message": fallback_message,
        "error_code": retrieved.get("error_code"),
        "template_name": retrieved.get("template_name"),
        "policy_status": retrieved.get("policy_status"),
        "parameters": dict(retrieved.get("parameters") or {}),
        "rows": list(retrieved.get("rows") or ()),
        "scope": scope_text,
        "prompt_style": prompt_style,
        "answers": _serialize_comparison(comparison),
        "trace": trace,
        "trace_tables": trace_tables,
        "clarification_options": clarification_options,
        "resolved_label": None,
        "prediction_handoff": prediction_handoff,
    }
    session.history.append(turn_record)
    return turn_record


def handle_chat_message(
    session: ConversationSession,
    message: str,
    *,
    parser: Any,
    graph_client: Any,
    answer_client: Any,
    model_pair: tuple[str, str] = (DEFAULT_MODEL_IDS[0], DEFAULT_MODEL_IDS[1]),
    prompt_style: str = "zero_shot",
    classifier_mode: str = "rule",
    label_index: EntityLabelIndex | None = None,
    logger: TurnLogger | None = None,
) -> dict[str, Any]:
    """Handle one free-text chat turn through parsing, state, retrieval, and LLM comparison."""
    cleaned = message.strip()
    if not cleaned:
        return {"status": "ignored_empty", "message": "Please enter a Formula 1 question."}

    index = label_index or EntityLabelIndex()
    parsed = _parse_with_pending_clarification(parser, cleaned, session, index)
    return execute_parsed_turn(
        session,
        question=cleaned,
        parsed=parsed,
        classifier_mode=classifier_mode,
        graph_client=graph_client,
        answer_client=answer_client,
        model_pair=model_pair,
        prompt_style=prompt_style,
        label_index=index,
        logger=logger,
    )


def apply_clarification_choice(
    session: ConversationSession,
    choice: Mapping[str, Any],
    *,
    graph_client: Any,
    answer_client: Any,
    model_pair: tuple[str, str] = (DEFAULT_MODEL_IDS[0], DEFAULT_MODEL_IDS[1]),
    prompt_style: str = "zero_shot",
    classifier_mode: str = "rule",
    label_index: EntityLabelIndex | None = None,
    logger: TurnLogger | None = None,
) -> dict[str, Any]:
    """Resolve an active clarification using an explicit button choice and continue."""
    pending = session.pending_clarification
    if pending is None:
        raise ValueError("No active pending clarification exists.")

    index = label_index or EntityLabelIndex()
    parsed = resolve_clarification_choice(pending, choice, index)
    chosen_label = str(choice.get("label") or choice.get("name") or choice.get("value") or "")
    for past in reversed(session.history):
        if past.get("status") in {"clarify_intent", "clarify_metric", "clarify_entities"} and not past.get("resolved_label"):
            past["resolved_label"] = chosen_label
            break

    session.clear_pending_clarification()
    return execute_parsed_turn(
        session,
        question=pending.original_question,
        parsed=parsed,
        classifier_mode=classifier_mode,
        graph_client=graph_client,
        answer_client=answer_client,
        model_pair=model_pair,
        prompt_style=prompt_style,
        label_index=index,
        logger=logger,
    )


def parse_and_validate_manual_inputs(
    raw_inputs: Mapping[str, Any],
    feature_specs: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, int | float] | None, dict[str, str], dict[str, bool]]:
    """Validate 15 manual form strings against feature_spec.json bounds and types."""
    parsed: dict[str, int | float] = {}
    errors: dict[str, str] = {}
    edited: dict[str, bool] = {}

    for spec in feature_specs:
        name = str(spec["name"])
        label = str(spec.get("label") or name)
        input_type = str(spec.get("input_type") or "number")
        minimum = float(spec["minimum"])
        maximum = float(spec["maximum"])
        default_val = float(spec["default"])
        validation_msg = str(
            spec.get("validation_message")
            or f"{name} must be between {minimum} and {maximum}."
        )

        raw_val = raw_inputs.get(name, "")
        if raw_val is None:
            errors[name] = f"{label} is required. {validation_msg}"
            edited[name] = True
            continue
        if isinstance(raw_val, bool):
            errors[name] = f"{label} must be numeric. {validation_msg}"
            edited[name] = True
            continue

        raw_str = str(raw_val).strip()
        if not raw_str:
            errors[name] = f"{label} is required. {validation_msg}"
            edited[name] = True
            continue

        try:
            numeric = float(raw_str)
        except ValueError:
            errors[name] = f"{label} must be a valid number. {validation_msg}"
            edited[name] = True
            continue

        if not math.isfinite(numeric):
            errors[name] = f"{label} must be finite. {validation_msg}"
            edited[name] = True
            continue

        if numeric < minimum or numeric > maximum:
            errors[name] = validation_msg
            edited[name] = abs(numeric - default_val) > 1e-9
            continue

        if input_type == "integer":
            if not numeric.is_integer():
                errors[name] = f"{label} must be a whole integer. {validation_msg}"
                edited[name] = True
                continue
            parsed[name] = int(numeric)
        else:
            parsed[name] = numeric

        edited[name] = abs(numeric - default_val) > 1e-9

    if errors:
        return None, errors, edited
    return parsed, {}, edited


def build_prediction_grounding_context(
    prediction_result: Mapping[str, Any],
    *,
    label_index: EntityLabelIndex | None = None,
) -> GroundingContext:
    """Create a strictly pre-race GroundingContext without any actual post-race outcome."""
    index = label_index or EntityLabelIndex()
    selection = dict(prediction_result.get("selection") or {})
    mode = str(selection.get("mode") or "manual")
    shap_block = prediction_result.get("shap") or {}

    entities: dict[str, Any] = {}
    for key in ("driver_id", "race_id", "year", "constructor_id", "circuit_id"):
        if key in selection:
            entities[key] = selection[key]

    row: dict[str, Any] = {
        "model_name": prediction_result.get("model_name", "LightGBM"),
        "podium_probability": prediction_result.get("probability"),
        "decision_threshold": prediction_result.get("threshold"),
        "predicted_label": prediction_result.get("predicted_label"),
        "shap_space": shap_block.get("space", "positive-class raw score (log-odds)"),
        "base_value": shap_block.get("base_value"),
        "raw_score": shap_block.get("raw_score"),
        "top_positive_contributors": shap_block.get("top_positive_contributors") or [],
        "top_negative_contributors": shap_block.get("top_negative_contributors") or [],
    }

    graph_context = prediction_result.get("graph_context")
    if isinstance(graph_context, Mapping) and graph_context.get("rows"):
        raw_ctx = graph_context["rows"][0]
        params = graph_context.get("parameters") or {}
        row["pre_race_graph_summary"] = {
            "before_date": params.get("before_date"),
            "recent_driver_results_count": len(raw_ctx.get("driver_history") or ()),
            "recent_constructor_results_count": len(raw_ctx.get("constructor_history") or ()),
            "recent_driver_circuit_results_count": len(raw_ctx.get("driver_circuit_history") or ()),
        }

    if mode == "historical" and "driver_id" in selection and "race_id" in selection:
        driver_label = index.format_slot("driver_id", selection["driver_id"])
        race_label = index.format_slot("race_id", selection["race_id"])
        question = (
            f"Explain the Milestone 1 LightGBM pre-race podium prediction for "
            f"{driver_label} at {race_label}."
        )
    else:
        question = (
            "Explain the Milestone 1 LightGBM pre-race podium prediction for these "
            "validated pre-race feature inputs."
        )

    scope = (
        "Saved Milestone 1 LightGBM model prediction and local SHAP values from strictly pre-race features. "
        "SHAP values describe model reliance in log-odds units, not causal effects. "
        "Any post-race actual outcome is excluded from the prompt."
    )
    return GroundingContext(
        question=question,
        intent="podium_prediction",
        entities=entities,
        rows=[row],
        scope=scope,
    )


def explain_prediction_with_models(
    prediction_result: Mapping[str, Any],
    *,
    model_pair: tuple[str, str],
    prompt_style: str,
    answer_client: Any,
    label_index: EntityLabelIndex | None = None,
    logger: TurnLogger | None = None,
    session_id: str = "app",
    turn_id: int = 0,
) -> dict[str, Any]:
    """Compare two LLMs explaining a prediction without leaking post-race outcomes."""
    context = build_prediction_grounding_context(prediction_result, label_index=label_index)
    comparison = compare_models(context, model_pair, answer_client, style=prompt_style)
    mode = str((prediction_result.get("selection") or {}).get("mode") or "manual")

    if logger is not None:
        logger.log_prediction_turn(
            session_id=session_id,
            turn_id=turn_id,
            mode=mode,
            user_message=context.question,
            prediction_result=prediction_result,
            comparison=comparison,
            prompt_style=prompt_style,
        )

    return {
        "question": context.question,
        "scope": context.scope,
        "prompt_style": prompt_style,
        "answers": _serialize_comparison(comparison),
    }


class HistoricalRaceCatalog:
    """Lazy read-only catalog from versioned milestone1/data/raw/ CSVs."""

    def __init__(self, raw_data_dir: str | Path | None = None) -> None:
        self.raw_data_dir = Path(raw_data_dir) if raw_data_dir else RAW_DATA_DIR
        self._races: list[dict[str, Any]] | None = None
        self._drivers: dict[int, str] | None = None
        self._constructors: dict[int, str] | None = None
        self._entries_by_race: dict[int, list[dict[str, Any]]] | None = None

    def _ensure_loaded(self) -> None:
        if self._races is not None:
            return
        with (self.raw_data_dir / "drivers.csv").open(encoding="utf-8-sig", newline="") as handle:
            self._drivers = {
                int(row["driverId"]): f"{row['forename']} {row['surname']}".strip()
                for row in csv.DictReader(handle)
            }
        with (self.raw_data_dir / "constructors.csv").open(encoding="utf-8-sig", newline="") as handle:
            self._constructors = {
                int(row["constructorId"]): str(row["name"])
                for row in csv.DictReader(handle)
            }
        with (self.raw_data_dir / "races.csv").open(encoding="utf-8-sig", newline="") as handle:
            races: list[dict[str, Any]] = []
            for row in csv.DictReader(handle):
                races.append(
                    {
                        "race_id": int(row["raceId"]),
                        "year": int(row["year"]),
                        "round": int(row["round"]),
                        "circuit_id": int(row["circuitId"]),
                        "name": str(row["name"]),
                        "date": str(row.get("date") or ""),
                    }
                )
            races.sort(key=lambda r: (r["year"], r["round"], r["race_id"]))
            self._races = races

        entries_map: dict[int, list[dict[str, Any]]] = {}
        seen_pairs: dict[tuple[int, int], dict[str, Any]] = {}
        with (self.raw_data_dir / "results.csv").open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                race_id = int(row["raceId"])
                driver_id = int(row["driverId"])
                constructor_id = int(row["constructorId"])
                grid_raw = str(row.get("grid") or "").strip()
                grid_val = int(grid_raw) if grid_raw.isdigit() else 0
                key = (race_id, driver_id)
                if key in seen_pairs:
                    existing = seen_pairs[key]
                    if existing["grid"] != grid_val or existing["constructor_id"] != constructor_id:
                        existing["has_conflict"] = True
                    continue
                entry = {
                    "race_id": race_id,
                    "driver_id": driver_id,
                    "driver_name": self._drivers.get(driver_id, f"Driver #{driver_id}"),
                    "constructor_id": constructor_id,
                    "constructor_name": self._constructors.get(constructor_id, f"Constructor #{constructor_id}"),
                    "grid": grid_val,
                    "has_conflict": False,
                }
                seen_pairs[key] = entry
                entries_map.setdefault(race_id, []).append(entry)

        for race_entries in entries_map.values():
            race_entries.sort(
                key=lambda item: (
                    0 if item["grid"] > 0 else 1,
                    item["grid"] if item["grid"] > 0 else 999,
                    item["driver_name"],
                )
            )
        self._entries_by_race = entries_map

    def seasons(self) -> list[int]:
        self._ensure_loaded()
        assert self._races is not None
        assert self._entries_by_race is not None
        years = {race["year"] for race in self._races if race["race_id"] in self._entries_by_race}
        return sorted(years, reverse=True)

    def races_for_season(self, year: int) -> list[dict[str, Any]]:
        self._ensure_loaded()
        assert self._races is not None
        assert self._entries_by_race is not None
        return [
            dict(race)
            for race in self._races
            if race["year"] == int(year) and race["race_id"] in self._entries_by_race
        ]

    def entries_for_race(self, race_id: int) -> list[dict[str, Any]]:
        self._ensure_loaded()
        assert self._entries_by_race is not None
        return [dict(item) for item in self._entries_by_race.get(int(race_id), ())]

    def race_by_id(self, race_id: int) -> dict[str, Any] | None:
        self._ensure_loaded()
        assert self._races is not None
        for race in self._races:
            if race["race_id"] == int(race_id):
                return dict(race)
        return None


_DEFAULT_FOLLOWUP_DRIVERS: tuple[tuple[int, str], ...] = (
    (1, "Lewis Hamilton"),
    (830, "Max Verstappen"),
    (4, "Fernando Alonso"),
)
_DEFAULT_FOLLOWUP_CONSTRUCTORS: tuple[tuple[int, str], ...] = (
    (6, "Ferrari"),
    (131, "Mercedes"),
    (9, "Red Bull"),
)
_DEFAULT_FOLLOWUP_CIRCUITS: tuple[tuple[int, str], ...] = (
    (9, "Silverstone"),
    (14, "Monza"),
    (6, "Monaco"),
)


def _alternate_year(year: int) -> int:
    if year >= 2024:
        return year - 1
    if year <= 1950:
        return year + 1
    return year - 1


def _pick_alternate_entity(
    candidates: tuple[tuple[int, str], ...],
    current_id: Any,
) -> tuple[int, str]:
    try:
        current_int = int(current_id) if current_id is not None else None
    except (TypeError, ValueError):
        current_int = None
    for cid, cname in candidates:
        if cid != current_int:
            return cid, cname
    return candidates[0]


def suggest_followup_prompts(
    cache: EntityCache,
    label_index: EntityLabelIndex | None = None,
) -> list[dict[str, str]]:
    """Return up to 3 elliptical follow-up chips derived from ``EntityCache``."""
    del label_index  # Reserved for future entity-specific prompt formatting.
    intent = cache.intent
    if not intent or cache.status == "empty":
        return []

    entities = dict(cache.entities or {})
    metric = str(cache.metric or "").strip().lower()
    suggestions: list[dict[str, str]] = []

    def _add(label: str, prompt: str) -> None:
        clean_prompt = prompt.strip()
        if not clean_prompt:
            return
        if any(item["prompt"].lower() == clean_prompt.lower() for item in suggestions):
            return
        suggestions.append({"label": label, "prompt": clean_prompt})

    year = entities.get("year")
    alt_year = _alternate_year(year) if isinstance(year, int) else None

    if intent == "driver_season_performance":
        if alt_year is not None:
            _add(f"SEASON {alt_year}", f"What about {alt_year}?")
        alt_metric = "wins" if metric != "wins" else "podiums"
        _add(f"METRIC · {alt_metric.upper()}", f"And {alt_metric}?")
        _, alt_driver = _pick_alternate_entity(_DEFAULT_FOLLOWUP_DRIVERS, entities.get("driver_id"))
        _add(f"DRIVER · {alt_driver.split()[-1].upper()}", f"What about {alt_driver}?")
    elif intent == "driver_circuit_performance":
        alt_metric = "wins" if metric != "wins" else "podiums"
        _add(f"METRIC · {alt_metric.upper()}", f"And {alt_metric}?")
        _, alt_circuit = _pick_alternate_entity(_DEFAULT_FOLLOWUP_CIRCUITS, entities.get("circuit_id"))
        _add(f"TRACK · {alt_circuit.upper()}", f"What about {alt_circuit}?")
        _, alt_driver = _pick_alternate_entity(_DEFAULT_FOLLOWUP_DRIVERS, entities.get("driver_id"))
        _add(f"DRIVER · {alt_driver.split()[-1].upper()}", f"What about {alt_driver}?")
    elif intent == "constructor_performance":
        if alt_year is not None:
            _add(f"SEASON {alt_year}", f"What about {alt_year}?")
        alt_metric = "wins" if metric != "wins" else "podiums"
        _add(f"METRIC · {alt_metric.upper()}", f"And {alt_metric}?")
        _, alt_team = _pick_alternate_entity(
            _DEFAULT_FOLLOWUP_CONSTRUCTORS, entities.get("constructor_id")
        )
        _add(f"TEAM · {alt_team.upper()}", f"What about {alt_team}?")
    elif intent == "head_to_head":
        if metric != "qualifying":
            _add("METRIC · QUALIFYING", "And head-to-head in qualifying?")
        else:
            _add("METRIC · FINISHES", "And head-to-head race finishes?")
        if alt_year is not None:
            _add(f"SEASON {alt_year}", f"What about {alt_year}?")
    elif intent == "race_results":
        if metric != "top_10":
            _add("METRIC · TOP 10", "And top 10?")
        if metric != "winner":
            _add("METRIC · WINNER", "And winner?")
        if metric != "podium":
            _add("METRIC · PODIUM", "And podium?")
        if metric != "classification":
            _add("METRIC · ORDER", "And classification?")
    elif intent == "circuit_facts":
        if metric != "country":
            _add("FACT · COUNTRY", "And country?")
        if metric != "altitude":
            _add("FACT · ALTITUDE", "And altitude?")
        _, alt_circuit = _pick_alternate_entity(_DEFAULT_FOLLOWUP_CIRCUITS, entities.get("circuit_id"))
        _add(f"TRACK · {alt_circuit.upper()}", f"What about {alt_circuit}?")
    elif intent == "qualifying_performance":
        if metric == "q3_appearances":
            if alt_year is not None:
                _add(f"SEASON {alt_year}", f"What about {alt_year}?")
            _, alt_driver = _pick_alternate_entity(_DEFAULT_FOLLOWUP_DRIVERS, entities.get("driver_id"))
            _add(f"DRIVER · {alt_driver.split()[-1].upper()}", f"What about {alt_driver}?")
        else:
            if metric != "pole":
                _add("QUALI · POLE", "And pole position?")
            if metric != "positions":
                _add("QUALI · GRID", "And qualifying positions?")
            if metric != "q_times":
                _add("QUALI · TIMES", "And Q1 times?")
    elif intent == "grid_position_gains":
        if metric != "largest_gain":
            _add("GRID · BIGGEST GAIN", "And biggest gain?")
        if metric != "largest_loss":
            _add("GRID · BIGGEST LOSS", "And lost the most?")
    elif intent == "pit_stops_strategy":
        if metric != "fastest":
            _add("PITS · FASTEST", "And fastest pit stop?")
        if metric != "average_count":
            _add("PITS · AVERAGE", "And average pit stops?")
    elif intent == "season_and_history":
        if alt_year is not None:
            _add(f"SEASON {alt_year}", f"What about {alt_year}?")
        if metric != "points_leader":
            _add("SEASON · LEADER", "And points leader?")
        if metric != "team_count":
            _add("SEASON · TEAMS", "And how many teams?")
        if metric != "driver_count":
            _add("SEASON · DRIVERS", "And how many drivers?")

    return suggestions[:3]


def compute_session_telemetry(history: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate live session turn, grounding, token, and latency metrics."""
    ready_turns = 0
    followup_turns = 0
    clarify_turns = 0
    refusal_turns = 0
    prediction_turns = 0
    grounded_calls = 0
    fallback_calls = 0
    total_input_tokens = 0
    total_output_tokens = 0
    per_model: dict[str, dict[str, Any]] = {}

    for turn in history:
        status = str(turn.get("status") or "")
        if status in {"success", "empty_result"}:
            ready_turns += 1
        elif status.startswith("clarify"):
            clarify_turns += 1
        elif status == "out_of_scope":
            refusal_turns += 1
        elif status == "prediction_view":
            prediction_turns += 1

        cache_snap = turn.get("cache_snapshot") or {}
        if (
            status in {"success", "empty_result"}
            and isinstance(cache_snap, Mapping)
            and (cache_snap.get("retained_slots") or [])
        ):
            followup_turns += 1

        if status != "success":
            continue

        for ans in turn.get("answers") or ():
            if not isinstance(ans, Mapping):
                continue
            model_id = str(ans.get("model_id") or "unknown")
            stats = per_model.setdefault(
                model_id,
                {
                    "model_id": model_id,
                    "display_name": MODEL_DISPLAY_NAMES.get(model_id, model_id),
                    "calls": 0,
                    "grounded": 0,
                    "fallback": 0,
                    "_latencies": [],
                    "total_tokens": 0,
                },
            )
            stats["calls"] += 1
            is_fallback = (
                bool(ans.get("used_fallback"))
                or bool(ans.get("fallback_used"))
                or bool(ans.get("error"))
            )
            if is_fallback:
                fallback_calls += 1
                stats["fallback"] += 1
            else:
                grounded_calls += 1
                stats["grounded"] += 1
                lat = ans.get("latency_seconds")
                if lat is None:
                    lat = ans.get("latency_s")
                if isinstance(lat, (int, float)) and not isinstance(lat, bool):
                    stats["_latencies"].append(float(lat))

            in_tok = int(ans.get("input_tokens") or 0)
            out_tok = int(ans.get("output_tokens") or 0)
            total_input_tokens += in_tok
            total_output_tokens += out_tok
            stats["total_tokens"] += in_tok + out_tok

    model_stats: list[dict[str, Any]] = []
    for stats in per_model.values():
        lats = stats.pop("_latencies")
        stats["avg_latency_s"] = round(sum(lats) / len(lats), 2) if lats else None
        model_stats.append(stats)

    return {
        "total_turns": len(history),
        "ready_turns": ready_turns,
        "followup_turns": followup_turns,
        "clarify_turns": clarify_turns,
        "refusal_turns": refusal_turns,
        "prediction_turns": prediction_turns,
        "grounded_calls": grounded_calls,
        "fallback_calls": fallback_calls,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_tokens": total_input_tokens + total_output_tokens,
        "model_stats": model_stats,
    }


def export_session_markdown(
    session: ConversationSession,
    label_index: EntityLabelIndex | None = None,
) -> str:
    """Render a sanitized Markdown report of the current pit-wall session."""
    telemetry = compute_session_telemetry(session.history)
    cache_entities = (
        label_index.format_entities(session.cache.entities)
        if label_index is not None
        else {str(k): str(v) for k, v in session.cache.entities.items()}
    )
    lines: list[str] = [
        "# F1 Pixel GP — Session Telemetry Report",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Laps (Turns):** {telemetry['total_turns']}",
        f"- **Follow-ups:** {telemetry['followup_turns']}",
        f"- **Grounded / Fallback LLM Calls:** {telemetry['grounded_calls']} / {telemetry['fallback_calls']}",
        f"- **Total Tokens:** {telemetry['total_tokens']:,} (In: {telemetry['total_input_tokens']:,}, Out: {telemetry['total_output_tokens']:,})",
        "",
        "## Radio Memory (Entity Cache)",
        "",
        f"- **Status:** `{session.cache.status}`",
        f"- **Intent:** `{session.cache.intent or 'None'}`",
        f"- **Metric:** `{session.cache.metric or 'None'}`",
    ]
    if cache_entities:
        entity_str = ", ".join(f"{k}={v}" for k, v in cache_entities.items())
        lines.append(f"- **Entities:** {entity_str}")
    else:
        lines.append("- **Entities:** None")

    if telemetry["model_stats"]:
        lines.extend(["", "## Model Performance", ""])
        for m in telemetry["model_stats"]:
            avg_lat = f"{m['avg_latency_s']:.2f}s" if m["avg_latency_s"] is not None else "—"
            lines.append(
                f"- **{m['display_name']}** (`{m['model_id']}`): "
                f"{m['grounded']} grounded / {m['fallback']} fallback · avg grounded latency {avg_lat} · {m['total_tokens']:,} tokens"
            )

    lines.extend(["", "## Turn Transcript", ""])
    if not session.history:
        lines.append("_No turns recorded yet._")
        return "\n".join(lines) + "\n"

    for turn in session.history:
        turn_id = int(turn.get("turn_id") or 0)
        status = str(turn.get("status") or "")
        timestamp = str(turn.get("timestamp") or "")
        question = str(turn.get("question") or "").strip()
        lines.append(f"### T{turn_id:02d} · {status} ({timestamp})")
        if question:
            lines.append(f"- **Question:** {question}")
        if status == "out_of_scope":
            lines.append(f"- **Refusal:** {turn.get('message') or 'Out-of-scope request refused cleanly.'}")
            lines.append("")
            continue

        if turn.get("intent"):
            lines.append(
                f"- **Intent / Metric:** `{turn['intent']}` / `{turn.get('metric') or '—'}`"
            )
        labels = turn.get("entity_labels") or {}
        if isinstance(labels, Mapping) and labels:
            lines.append(
                "- **Entities:** " + ", ".join(f"{k}={v}" for k, v in labels.items())
            )
        if turn.get("message"):
            lines.append(f"- **Status Note:** {turn['message']}")
        if turn.get("template_name"):
            row_count = len(turn.get("rows") or ())
            lines.append(f"- **Retrieval:** `{turn['template_name']}` ({row_count} rows)")
        if turn.get("scope"):
            lines.append(f"- **Data Scope:** {turn['scope']}")

        for ans in turn.get("answers") or ():
            if not isinstance(ans, Mapping):
                continue
            model_id = str(ans.get("model_id") or "")
            display = MODEL_DISPLAY_NAMES.get(model_id, model_id)
            is_fallback = (
                bool(ans.get("used_fallback"))
                or bool(ans.get("fallback_used"))
                or bool(ans.get("error"))
            )
            mode = "FALLBACK" if is_fallback else "GROUNDED"
            lat = ans.get("latency_seconds")
            if lat is None:
                lat = ans.get("latency_s")
            lat_txt = f"{float(lat):.2f}s" if isinstance(lat, (int, float)) else "—"
            lines.append(f"- **{display}** (`{mode}`, {lat_txt}):")
            if ans.get("error"):
                lines.append(f"  - Error: `{ans['error']}`")
            text_body = str(ans.get("answer") or ans.get("text") or "").strip()
            if text_body:
                lines.append(f"  - {text_body}")

        lines.append("")

    return "\n".join(lines)


def score_race_grid(
    service: Any,
    catalog: HistoricalRaceCatalog,
    race_id: int,
) -> dict[str, Any]:
    """Score every valid entry in a historical Grand Prix for the Timing Tower."""
    race = catalog.race_by_id(int(race_id)) or {"race_id": int(race_id), "name": f"Race #{race_id}", "year": ""}
    entries = catalog.entries_for_race(int(race_id))
    scored: list[dict[str, Any]] = []
    skipped = 0

    for entry in entries:
        try:
            res = service.predict_historical(
                driver_id=int(entry["driver_id"]),
                race_id=int(race_id),
            )
        except (PredictionInputError, PredictionError):
            skipped += 1
            continue

        actual = res.get("actual_outcome")
        scored.append(
            {
                "driver_id": int(entry["driver_id"]),
                "driver_name": entry["driver_name"],
                "constructor_id": int(entry["constructor_id"]),
                "constructor_name": entry["constructor_name"],
                "grid": int(entry["grid"]),
                "probability": float(res["probability"]),
                "predicted_label": str(res["predicted_label"]),
                "actual_position": actual.get("position_order") if isinstance(actual, Mapping) else None,
                "actual_is_podium": bool(actual.get("is_podium")) if isinstance(actual, Mapping) else False,
            }
        )

    scored.sort(key=lambda item: (-item["probability"], item["grid"] if item["grid"] > 0 else 999, item["driver_name"]))
    for rank, item in enumerate(scored, start=1):
        item["rank"] = rank

    return {
        "race_id": int(race_id),
        "race_name": str(race.get("name") or f"Race #{race_id}"),
        "year": race.get("year"),
        "threshold": float(service.threshold),
        "entries": scored,
        "skipped": skipped,
    }


def compute_demo_checklist(
    history: Sequence[Mapping[str, Any]],
    *,
    has_prediction: bool = False,
) -> list[dict[str, Any]]:
    """Track live demonstration milestones across chat and prediction views."""
    has_followup = any(
        str(t.get("status") or "") in {"success", "empty_result"}
        and bool(((t.get("cache_snapshot") or {}).get("retained_slots")) if isinstance(t.get("cache_snapshot"), Mapping) else False)
        for t in history
    )
    has_clarify = any(str(t.get("status") or "").startswith("clarify") for t in history)
    has_trace = any(str(t.get("status") or "") == "success" and bool(t.get("trace")) for t in history)
    has_oos = any(str(t.get("status") or "") == "out_of_scope" and t.get("trace") is None for t in history)

    return [
        {
            "id": "followup",
            "label": "Multi-Hop Follow-Up",
            "hint": "Reuse Radio Memory across turns",
            "done": has_followup,
        },
        {
            "id": "clarify",
            "label": "Ambiguity Clarification",
            "hint": "Trigger & resolve Yellow Flag",
            "done": has_clarify,
        },
        {
            "id": "trace",
            "label": "Graph / Cypher Trace",
            "hint": "Inspect verified Neo4j subgraph",
            "done": has_trace,
        },
        {
            "id": "oos",
            "label": "Out-of-Scope Refusal",
            "hint": "Refuse cleanly (0 DB · 0 LLM)",
            "done": has_oos,
        },
        {
            "id": "prediction",
            "label": "Pre-Race Podium + SHAP",
            "hint": "Score LightGBM & SHAP additivity",
            "done": bool(has_prediction),
        },
    ]

