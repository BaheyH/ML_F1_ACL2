"""Structured turn logging and retrieval-trace helpers."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from milestone3.src.grounded_answer import Comparison, comparison_records

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REDACTED = "[REDACTED]"

_SENSITIVE_KEY_MARKERS = (
    "password",
    "api_key",
    "secret",
    "token_value",
    "authorization",
    "credential",
)
_EXACT_SENSITIVE_KEYS = frozenset({"token", "auth", "key"})

_BEARER_RE = re.compile(r"Bearer\s+\S+", re.IGNORECASE)
_OPENROUTER_KEY_RE = re.compile(r"sk-or-v1-\S+", re.IGNORECASE)
_GENERIC_SK_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")
_URI_CREDS_RE = re.compile(r"://([^/\s:@]+):([^/\s@]+)@")


def _mask_string(text: str) -> str:
    masked = _BEARER_RE.sub(f"Bearer {REDACTED}", text)
    masked = _OPENROUTER_KEY_RE.sub(REDACTED, masked)
    masked = _GENERIC_SK_RE.sub(REDACTED, masked)
    masked = _URI_CREDS_RE.sub(f"://{REDACTED}:{REDACTED}@", masked)
    return masked


def sanitize_for_log(value: Any) -> Any:
    """Recursively copy and redact secrets without altering token counts or data rows."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _mask_string(value)
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            lower_key = key.lower()
            if lower_key in _EXACT_SENSITIVE_KEYS or any(
                marker in lower_key for marker in _SENSITIVE_KEY_MARKERS
            ):
                cleaned[key] = REDACTED
            else:
                cleaned[key] = sanitize_for_log(item)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [sanitize_for_log(item) for item in value]
    return _mask_string(str(value))


def default_log_path(session_id: str, logs_dir: Path | None = None) -> Path:
    """Return the ignored JSONL path for a given conversation session."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", session_id.strip() or "default")
    base_dir = Path(logs_dir) if logs_dir is not None else PROJECT_ROOT / "milestone3" / "logs"
    return base_dir / f"session_{safe_id}.jsonl"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TurnLogger:
    """Append-only structured JSONL turn logger under milestone3/logs/."""

    def __init__(self, log_path: str | Path) -> None:
        self.log_path = Path(log_path)

    def append(self, record: Mapping[str, Any]) -> dict[str, Any]:
        sanitized = sanitize_for_log(dict(record))
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(sanitized, ensure_ascii=False, default=str)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return sanitized

    def log_chat_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        status: str,
        user_message: str,
        classifier_mode: str,
        parsed: Mapping[str, Any] | None,
        retrieved: Mapping[str, Any] | None,
        trace: Mapping[str, Any] | None,
        cache_snapshot: Mapping[str, Any] | None,
        comparison: Comparison | None = None,
        fallback_message: str | None = None,
        prompt_style: str | None = None,
    ) -> list[dict[str, Any]]:
        parsed_map = dict(parsed or {})
        retrieved_map = dict(retrieved or {})
        is_out_of_scope = (
            status == "out_of_scope"
            or parsed_map.get("intent") == "out_of_scope"
            or retrieved_map.get("intent") == "out_of_scope"
        )

        if is_out_of_scope:
            template_name = None
            policy_status = None
            cypher = None
            parameters: dict[str, Any] = {}
            results: list[dict[str, Any]] = []
            evidence_status = None
        else:
            trace_map = dict(trace or {})
            template_name = trace_map.get("template_name") or retrieved_map.get("template_name")
            policy_status = trace_map.get("policy_status") or retrieved_map.get("policy_status")
            cypher = trace_map.get("cypher")
            parameters = dict(trace_map.get("parameters") or retrieved_map.get("parameters") or {})
            results = list(trace_map.get("raw_rows") or retrieved_map.get("rows") or [])
            evidence_status = trace_map.get("evidence_status")

        base_record: dict[str, Any] = {
            "timestamp": _utc_now_iso(),
            "session_id": session_id,
            "turn_id": int(turn_id),
            "turn_type": "chat",
            "status": status,
            "user_message": user_message,
            "classifier_mode": classifier_mode,
            "intent": parsed_map.get("intent") or retrieved_map.get("intent"),
            "metric": parsed_map.get("metric") or retrieved_map.get("metric"),
            "entities": dict(parsed_map.get("entities") or {}),
            "cache_snapshot": dict(cache_snapshot or {}),
            "template_name": template_name,
            "policy_status": policy_status,
            "cypher": cypher,
            "parameters": parameters,
            "results": results,
            "evidence_status": evidence_status,
            "prompt_style": prompt_style,
        }

        written: list[dict[str, Any]] = []
        if comparison is not None:
            for item in comparison_records(comparison):
                row = {
                    **base_record,
                    "prompt_style": item.get("prompt_style"),
                    "prompt": item.get("prompt"),
                    "answer": item.get("answer"),
                    "model_id": item.get("model_id"),
                    "latency_seconds": item.get("latency_seconds"),
                    "input_tokens": item.get("input_tokens"),
                    "output_tokens": item.get("output_tokens"),
                    "error": item.get("error"),
                    "used_fallback": bool(item.get("used_fallback", False)),
                }
                written.append(self.append(row))
            return written

        single = {
            **base_record,
            "prompt": None,
            "answer": fallback_message if fallback_message is not None else retrieved_map.get("message"),
            "model_id": None,
            "latency_seconds": 0.0,
            "input_tokens": None,
            "output_tokens": None,
            "error": retrieved_map.get("error_code"),
            "used_fallback": False,
        }
        written.append(self.append(single))
        return written

    def log_prediction_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        mode: str,
        user_message: str,
        prediction_result: Mapping[str, Any],
        comparison: Comparison | None = None,
        prompt_style: str | None = None,
    ) -> list[dict[str, Any]]:
        graph_context = prediction_result.get("graph_context")
        if isinstance(graph_context, Mapping):
            trace_block = graph_context.get("trace") or {}
            template_name = graph_context.get("query_name")
            cypher = trace_block.get("cypher")
            parameters = dict(graph_context.get("parameters") or {})
            results = list(graph_context.get("rows") or [])
        else:
            template_name = None
            cypher = None
            parameters = {}
            results = []

        shap_block = prediction_result.get("shap") or {}
        base_record: dict[str, Any] = {
            "timestamp": _utc_now_iso(),
            "session_id": session_id,
            "turn_id": int(turn_id),
            "turn_type": "prediction",
            "mode": mode,
            "status": prediction_result.get("execution_status", "success"),
            "user_message": user_message,
            "intent": "podium_prediction",
            "metric": "predict",
            "entities": dict(prediction_result.get("selection") or {}),
            "selection": dict(prediction_result.get("selection") or {}),
            "probability": prediction_result.get("probability"),
            "threshold": prediction_result.get("threshold"),
            "predicted_class": prediction_result.get("predicted_class"),
            "predicted_label": prediction_result.get("predicted_label"),
            "shap_additivity_verified": shap_block.get("additivity_verified"),
            "actual_outcome_metadata": prediction_result.get("actual_outcome"),
            "template_name": template_name,
            "cypher": cypher,
            "parameters": parameters,
            "results": results,
            "prompt_style": prompt_style,
        }

        written: list[dict[str, Any]] = []
        if comparison is not None:
            for item in comparison_records(comparison):
                row = {
                    **base_record,
                    "prompt_style": item.get("prompt_style"),
                    "prompt": item.get("prompt"),
                    "answer": item.get("answer"),
                    "model_id": item.get("model_id"),
                    "latency_seconds": item.get("latency_seconds"),
                    "input_tokens": item.get("input_tokens"),
                    "output_tokens": item.get("output_tokens"),
                    "error": item.get("error"),
                    "used_fallback": bool(item.get("used_fallback", False)),
                }
                written.append(self.append(row))
            return written

        single = {
            **base_record,
            "prompt": None,
            "answer": prediction_result.get("predicted_label"),
            "model_id": prediction_result.get("model_name"),
            "latency_seconds": 0.0,
            "input_tokens": None,
            "output_tokens": None,
            "error": None,
            "used_fallback": False,
        }
        written.append(self.append(single))
        return written

    def read_text(self) -> str:
        if not self.log_path.is_file():
            return ""
        return self.log_path.read_text(encoding="utf-8")

    def record_count(self) -> int:
        if not self.log_path.is_file():
            return 0
        with self.log_path.open("r", encoding="utf-8") as handle:
            return sum(1 for line in handle if line.strip())
