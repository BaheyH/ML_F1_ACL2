"""Member 2 coordinator between Member 1 parse results and read-only retrieval.

This module never resolves names, writes Cypher, or opens a database directly.
It accepts the canonical IDs supplied by ``Member1Pipeline.parse`` and sends
only approved registered templates through ``Neo4jReadOnlyClient``.
"""

from __future__ import annotations

from typing import Any, Mapping

from .cypher_templates import (
    ApprovalStatus,
    InvalidParameterTypeError,
    InvalidParameterValueError,
    MissingRequiredParametersError,
    PendingApprovalError,
    REGISTRY,
    TemplateRegistry,
    UnexpectedParametersError,
    UnknownIntentError,
    UnknownMetricError,
)
from .neo4j_client import (
    Neo4jAuthenticationError,
    Neo4jClientError,
    Neo4jConfigurationError,
    Neo4jConnectionError,
    Neo4jQueryExecutionError,
    Neo4jReadOnlyClient,
)


# Member 1 already returns these canonical graph IDs and years.  Keeping the
# mapping explicit prevents a future caller from treating display names as IDs.
ENTITY_TO_PARAMETER = {
    "driver_id": "driver_id",
    "driver_a_id": "driver_a_id",
    "driver_b_id": "driver_b_id",
    "constructor_id": "constructor_id",
    "circuit_id": "circuit_id",
    "race_id": "race_id",
    "year": "year",
    "start_year": "start_year",
    "end_year": "end_year",
}

_SPECIAL_MESSAGES = {
    "prediction_view": "This request belongs to the prediction view.",
    "out_of_scope": "This request is outside the knowledge graph retrieval scope.",
    "clarify_intent": "Please clarify the requested Formula 1 question type.",
    "clarify_metric": "Please clarify which statistic is required.",
    "clarify_entities": "Please clarify the required Formula 1 entities.",
}


class UnmappedTemplateParameterError(RuntimeError):
    """Raised when a registered template cannot consume a canonical entity slot."""


def _response(
    status: str,
    intent: str | None,
    metric: str | None,
    *,
    message: str,
    template_name: str | None = None,
    parameters: Mapping[str, Any] | None = None,
    columns: list[str] | None = None,
    rows: list[dict[str, Any]] | None = None,
    error_code: str | None = None,
    policy_status: str | None = None,
    actual_columns: list[str] | None = None,
) -> dict[str, Any]:
    """Create the stable, JSON-serializable handoff to Member 3 and Member 4."""

    result_rows = [] if rows is None else rows
    return {
        "status": status,
        "intent": intent,
        "metric": metric,
        "template_name": template_name,
        "parameters": dict(parameters or {}),
        "columns": list(columns or []),
        "rows": result_rows,
        "row_count": len(result_rows),
        "error_code": error_code,
        "policy_status": policy_status,
        "actual_columns": actual_columns,
        "message": message,
    }


class RetrievalEngine:
    """Route a Member 1 parsed result to an approved, read-only template."""

    def __init__(
        self,
        client: Neo4jReadOnlyClient,
        *,
        registry: TemplateRegistry = REGISTRY,
        allow_development: bool = False,
    ) -> None:
        self._client = client
        self._registry = registry
        self._allow_development = allow_development

    @staticmethod
    def _template_parameters(template: Any, entities: Mapping[str, Any]) -> dict[str, Any]:
        """Select only the entity keys declared by the matched template."""

        parameters: dict[str, Any] = {}
        for parameter in template.required_parameters + template.optional_parameters:
            entity_key = ENTITY_TO_PARAMETER.get(parameter)
            if entity_key is None:
                raise UnmappedTemplateParameterError(
                    f"Template {template.name!r} declares unmapped parameter {parameter!r}"
                )
            if entity_key in entities:
                parameters[parameter] = entities[entity_key]
        return parameters

    def retrieve(self, parsed: Mapping[str, Any] | None) -> dict[str, Any]:
        """Handle one Member 1 parse result without accepting arbitrary Cypher."""

        if not isinstance(parsed, Mapping):
            return _response(
                "invalid_parse",
                None,
                None,
                message="The parser result must be a mapping.",
                error_code="parse_not_mapping",
            )

        status = parsed.get("status")
        intent = parsed.get("intent")
        metric = parsed.get("metric")
        if not isinstance(status, str) or not status:
            return _response(
                "invalid_parse",
                None,
                None,
                message="The parser result is missing a valid status.",
                error_code="missing_or_invalid_status",
            )
        if status in _SPECIAL_MESSAGES:
            return _response(
                status,
                intent,
                metric,
                message=parsed.get("prompt") or _SPECIAL_MESSAGES[status],
                error_code=status,
            )

        if status != "ready":
            return _response(
                "unsupported_intent",
                intent,
                metric,
                message="The parsed request is not ready for graph retrieval.",
                error_code="unready_parse",
            )

        required_fields = ("intent", "metric", "entities")
        missing_fields = tuple(field for field in required_fields if field not in parsed)
        if missing_fields:
            return _response(
                "invalid_parse",
                intent if isinstance(intent, str) else None,
                metric if isinstance(metric, str) else None,
                message="The ready parser result is missing required fields.",
                error_code="missing_top_level_" + "_".join(missing_fields),
            )
        if not isinstance(intent, str) or not intent or not isinstance(metric, str) or not metric:
            return _response(
                "invalid_parse",
                intent if isinstance(intent, str) else None,
                metric if isinstance(metric, str) else None,
                message="The ready parser result has invalid intent or metric fields.",
                error_code="invalid_intent_or_metric",
            )

        entities = parsed.get("entities", {})
        missing = parsed.get("missing", [])
        ambiguous = parsed.get("ambiguous", [])
        if parsed.get("needs_clarification") or missing or ambiguous:
            return _response(
                "missing_entity",
                intent,
                metric,
                message=parsed.get("prompt") or "Required entities need clarification.",
                error_code="clarification_required",
            )
        if not isinstance(entities, Mapping):
            return _response(
                "invalid_parameters",
                intent,
                metric,
                message="Resolved entities must be a mapping of canonical IDs and years.",
                error_code="entities_not_mapping",
            )

        try:
            template = self._registry.get(intent, metric)
        except UnknownIntentError:
            return _response(
                "unsupported_intent", intent, metric,
                message="This intent has no registered graph retrieval template.",
                error_code="unknown_intent",
            )
        except UnknownMetricError:
            return _response(
                "unsupported_metric", intent, metric,
                message="This metric has no registered template for the detected intent.",
                error_code="unknown_metric",
            )

        try:
            parameters = self._template_parameters(template, entities)
        except UnmappedTemplateParameterError:
            return _response(
                "integration_error", intent, metric,
                template_name=template.name,
                message="The registered template has an unmapped entity parameter.",
                error_code="unmapped_template_parameter",
            )
        policy_status = template.approval_status.value
        if template.approval_status is not ApprovalStatus.APPROVED and not (
            self._allow_development and template.development_enabled
        ):
            return _response(
                "pending_approval", intent, metric,
                template_name=template.name, parameters=parameters,
                message="This graph metric awaits team approval and cannot be executed.",
                error_code="pending_template",
                policy_status=policy_status,
            )

        try:
            prepared = template.prepare_parameters(parameters)
        except MissingRequiredParametersError as error:
            return _response(
                "missing_entity", intent, metric,
                template_name=template.name, parameters=parameters,
                message="A required graph entity is missing.",
                error_code="missing_" + "_".join(error.missing),
            )
        except (UnexpectedParametersError, InvalidParameterTypeError, InvalidParameterValueError):
            return _response(
                "invalid_parameters", intent, metric,
                template_name=template.name, parameters=parameters,
                message="Resolved graph parameters are invalid for this metric.",
                error_code="invalid_parameters",
            )

        try:
            result = self._client.execute(intent, metric, prepared)
        except PendingApprovalError:
            # Defensive: the client independently enforces this invariant.
            return _response(
                "pending_approval", intent, metric, template_name=template.name,
                parameters=prepared,
                message="This graph metric awaits team approval and cannot be executed.",
                error_code="pending_template",
                policy_status=policy_status,
            )
        except (Neo4jConfigurationError, Neo4jConnectionError, Neo4jAuthenticationError):
            return _response(
                "database_connection_error", intent, metric, template_name=template.name,
                parameters=prepared,
                message="The graph database connection is unavailable.",
                error_code="database_connection_error",
            )
        except Neo4jQueryExecutionError:
            return _response(
                "query_execution_error", intent, metric, template_name=template.name,
                parameters=prepared,
                message="The approved graph query could not be executed.",
                error_code="query_execution_error",
            )
        except Neo4jClientError:
            return _response(
                "query_execution_error", intent, metric, template_name=template.name,
                parameters=prepared,
                message="The graph retrieval request failed.",
                error_code="client_error",
            )

        rows = list(result["rows"])
        columns = list(result["columns"])
        if not rows:
            return _response(
                "empty_result", intent, metric, template_name=template.name,
                parameters=prepared, columns=columns, rows=rows,
                policy_status=policy_status,
                actual_columns=result.get("actual_columns"),
                message="The knowledge graph has no data for that question.",
            )
        return _response(
            "success", intent, metric, template_name=template.name,
            parameters=prepared, columns=columns, rows=rows,
            policy_status=policy_status,
            actual_columns=result.get("actual_columns"),
            message="Graph retrieval completed successfully.",
        )
