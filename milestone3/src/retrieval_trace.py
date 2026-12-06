"""Member 2 adapters for grounded answers and bounded graph evidence."""

from __future__ import annotations

from typing import Any, Mapping

from .cypher_templates import REGISTRY
from .neo4j_client import Neo4jClientError, Neo4jReadOnlyClient


_EVIDENCE_KIND = {
    **dict.fromkeys(("race_winner", "race_podium", "race_top_10", "race_classification",
                     "grid_largest_gain", "grid_largest_loss", "grid_driver_gain"), "result"),
    **dict.fromkeys(("circuit_country", "circuit_location", "circuit_altitude"), "circuit"),
    **dict.fromkeys(("qualifying_pole", "qualifying_positions", "qualifying_q_times"), "qualifying"),
    **dict.fromkeys(("pit_fastest", "pit_driver_stops"), "pit"),
}


def grounding_payload(question: str, parsed: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    """Return keyword-compatible GroundingContext arguments for Member 3."""

    intent = str(result.get("intent") or parsed.get("intent") or "out_of_scope")
    rows = [] if intent == "out_of_scope" else list(result.get("rows") or [])
    template_name = result.get("template_name")
    scope = ""
    if template_name:
        template = REGISTRY.get(str(result["intent"]), str(result["metric"]))
        scope = f"{template.description} {template.aggregation} Policy status: {template.approval_status.value}."
    return {
        "question": question,
        "intent": intent,
        "entities": dict(parsed.get("entities") or {}),
        "rows": rows,
        "scope": scope,
    }


def retrieval_trace(
    client: Neo4jReadOnlyClient,
    parsed: Mapping[str, Any],
    result: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Expose registered Cypher, bound values, raw rows, and bounded real edges."""

    if result.get("intent") == "out_of_scope" or parsed.get("status") == "out_of_scope":
        return None
    template_name = result.get("template_name")
    if not template_name:
        return {"status": result.get("status"), "rows": list(result.get("rows") or [])}
    template = REGISTRY.get(str(result["intent"]), str(result["metric"]))
    parameters = dict(result.get("parameters") or {})
    rows = list(result.get("rows") or [])
    kind = _EVIDENCE_KIND.get(template.name)
    evidence = []
    evidence_status = "aggregate_or_tabular" if kind is None else "no_rows"
    if kind and rows and result.get("status") == "success":
        try:
            evidence = client.fetch_fact_evidence(kind, rows)
            evidence_status = ("verified" if [path["row_index"] for path in evidence]
                               == list(range(len(rows))) else "incomplete")
        except Neo4jClientError:
            evidence_status = "error"
    nodes = {node["id"]: node for path in evidence for node in path["nodes"]}
    edges = {edge["id"]: edge for path in evidence for edge in path["edges"]}
    statements = [
        f"({':'.join(nodes[e['source']]['labels'])})-[:{e['type']}]->({':'.join(nodes[e['target']]['labels'])})"
        for e in edges.values()
    ]
    return {
        "intent": result.get("intent"), "metric": result.get("metric"),
        "entities": dict(parsed.get("entities") or {}),
        "template_name": template.name, "cypher": template.query,
        "parameters": parameters, "raw_rows": rows,
        "policy_status": template.approval_status.value,
        "aggregate_only": kind is None and template.name != "season_team_changes",
        "supporting_graph": evidence, "evidence_status": evidence_status,
        "nodes": list(nodes.values()), "edges": list(edges.values()),
        "relationship_statements": statements,
    }
