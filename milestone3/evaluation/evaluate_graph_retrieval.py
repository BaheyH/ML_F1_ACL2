"""Run Member 1 routing offline and compare live registered queries with MS2 CSVs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from math import isclose
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.cypher_templates import ApprovalStatus, REGISTRY
from milestone3.src.grounded_answer import GroundingContext
from milestone3.src.neo4j_client import Neo4jClientError, Neo4jReadOnlyClient
from milestone3.src.retrieval_engine import RetrievalEngine
from milestone3.src.retrieval_trace import grounding_payload, retrieval_trace

from .ms2_csv_gold import calculate_gold

DATASET_PATH = Path(__file__).with_name("graph_retrieval_qa.json")


def load_cases(path: Path = DATASET_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def validate_dataset(cases: list[Mapping[str, Any]]) -> None:
    if len(cases) < 30 or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("QA needs at least 30 cases with unique IDs")
    questions = {(case["expected_intent"], case["question"]) for case in cases if case["expected_template"]}
    covered = Counter(intent for intent, _ in questions)
    templates = {case["expected_template"] for case in cases}
    for template in REGISTRY.list_templates():
        if template.name not in templates or covered[template.intent] < 4:
            raise ValueError(f"Insufficient coverage for {template.name}")
    for case in cases:
        if case["expected_template"] is None:
            if case["expected_status"] not in {"clarify_entities", "clarify_intent", "clarify_metric",
                                               "out_of_scope", "prediction_view"}:
                raise ValueError(f"Invalid non-retrieval status for {case['id']}")
            continue
        template = REGISTRY.get(case["expected_intent"], case["expected_metric"])
        if case["expected_template"] != template.name:
            raise ValueError(f"Invalid expected template for {case['id']}")
        if case["expected_policy_status"] != template.approval_status.value:
            raise ValueError(f"Fixture policy differs from registry for {case['id']}")
        template.prepare_parameters(case["expected_parameters"])
        if not isinstance(case["gold_facts"], list) or any(
            set(row) != set(template.result_columns) for row in case["gold_facts"]
        ):
            raise ValueError(f"Missing or incomplete CSV fixture for {case['id']}")
        if case["expected_status"] != ("success" if case["gold_facts"] else "empty_result"):
            raise ValueError(f"Wrong fixture status for {case['id']}")


def row_difference(expected, observed):
    """Compare the complete ordered projection, including nulls and empty results."""
    if len(expected) != len(observed):
        return {"expected_rows": len(expected), "actual_rows": len(observed)}
    for index, (left, right) in enumerate(zip(expected, observed)):
        if left.keys() != right.keys():
            return {"index": index, "expected_keys": sorted(left), "actual_keys": sorted(right)}
        for key, value in left.items():
            actual = right[key]
            if type(value) is float and type(actual) in (float, int):
                equal = isclose(value, actual, rel_tol=1e-10, abs_tol=1e-10)
            else:
                equal = type(value) is type(actual) and value == actual
            if not equal:
                return {"index": index, "column": key, "expected": value, "actual": actual}
    return None


def verify_csv_gold(case: Mapping[str, Any]) -> bool | None:
    name = case["expected_template"]
    if name is None:
        return None
    return row_difference(calculate_gold(name, case["expected_parameters"]), case["gold_facts"]) is None


class OfflineFixtureClient:
    """Capture routing calls using freshly computed independent rows."""

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, intent, metric, parameters):
        self.calls.append((intent, metric, dict(parameters)))
        return {"columns": list(REGISTRY.get(intent, metric).result_columns), "rows": self.rows}


def _percent(numerator, denominator):
    return round(100 * numerator / denominator, 2) if denominator else None


def evaluate_cases(cases=None, *, live_client=None):
    cases = load_cases() if cases is None else list(cases)
    validate_dataset(cases)
    parser = Member1Pipeline(mode="rule")
    routes, live = [], []
    sessions = {}
    for case in cases:
        name = case["expected_template"]
        template = REGISTRY.get(case["expected_intent"], case["expected_metric"]) if name else None
        parameters = template.prepare_parameters(case["expected_parameters"]) if template else {}
        gold = calculate_gold(name, parameters) if template else []
        policy = template.approval_status.value if template else None
        pending = template is not None and template.approval_status is ApprovalStatus.PENDING_TEAM_APPROVAL
        session = case.get("session")
        parsed = parser.parse(case["question"], previous=sessions.get(session))
        if session and parsed["status"] == "ready":
            sessions[session] = parsed
        fixture = OfflineFixtureClient(gold)
        engine = RetrievalEngine(fixture, allow_development=True)
        result = engine.retrieve(parsed)
        ground = GroundingContext(**grounding_payload(case["question"], parsed, result))
        blocked = OfflineFixtureClient(gold)
        default_result = RetrievalEngine(blocked).retrieve(parsed) if pending else None
        checks = {
            "intent": parsed.get("intent") == case["expected_intent"],
            "metric": parsed.get("metric") == case["expected_metric"],
            "entities": parsed.get("entities") == case["expected_entities"],
            "ambiguity": not case.get("expected_ambiguous_ids") or
            sorted(option["id"] for item in parsed.get("ambiguous", []) for option in item["options"])
            == case["expected_ambiguous_ids"],
            "template": result["template_name"] == name,
            "parameters": result["parameters"] == parameters,
            "status": result["status"] == case["expected_status"],
            "policy_status": result["policy_status"] == policy,
            "retrieval_calls": len(fixture.calls) == int(template is not None),
            "grounding": list(ground.rows) == gold and (not gold or policy in ground.scope),
        }
        if pending:
            checks["policy_gate"] = not blocked.calls and default_result["status"] == "pending_approval"
        if case["expected_status"] == "out_of_scope":
            checks["no_trace"] = retrieval_trace(fixture, parsed, result) is None
        routes.append({
            "id": case["id"], "status": result["status"], "client_calls": len(fixture.calls),
            "intent": parsed.get("intent"), "metric": parsed.get("metric"), "entities": parsed.get("entities"),
            "failures": [key for key, passed in checks.items() if not passed],
        })

        if live_client is None or template is None:
            continue
        # Run the reference route even if the parser failed. That isolates Cypher
        # correctness from question phrasing and prevents querying a wrong entity.
        reference = {"status": "ready", "intent": template.intent, "metric": template.metric,
                     "entities": parameters}
        started = perf_counter()
        table = RetrievalEngine(live_client, allow_development=True).retrieve(reference)
        elapsed_ms = round((perf_counter() - started) * 1000, 2)
        item = {
            "id": case["id"], "template": name, "policy_status": policy, "parameters": parameters,
            "execution_status": table["status"], "elapsed_ms": elapsed_ms,
            "expected_columns": list(template.result_columns),
            "actual_columns": table.get("actual_columns"), "row_count": table["row_count"],
            "gold_facts": gold, "actual_rows": table["rows"], "failures": [],
        }
        if table["status"] not in {"success", "empty_result"}:
            item["failures"].append(table["status"])
        else:
            if table.get("actual_columns") != list(template.result_columns):
                item["failures"].append("columns")
            if (difference := row_difference(gold, table["rows"])) is not None:
                item.update(row_difference=difference)
                item["failures"].append("rows")
            if table["status"] != case["expected_status"]:
                item["failures"].append("result_status")
            try:
                trace = retrieval_trace(live_client, reference, table)
                if trace and trace["evidence_status"] == "error":
                    item["failures"].append("evidence_query")
                elif trace and trace["evidence_status"] == "incomplete":
                    item["failures"].append("evidence_coverage")
                item["evidence_status"] = trace["evidence_status"] if trace else None
                item["evidence_rows"] = len(trace["supporting_graph"]) if trace else 0
            except Neo4jClientError:
                item["failures"].append("evidence_query")
        live.append(item)

    def summary(observations):
        failures = Counter(category for item in observations for category in item["failures"])
        passed = sum(not item["failures"] for item in observations)
        return {"total": len(observations), "passed": passed, "accuracy_percent": _percent(passed, len(observations)),
                "failure_categories": dict(failures), "failed_ids": [i["id"] for i in observations if i["failures"]]}

    csv_failed = [case["id"] for case in cases if verify_csv_gold(case) is False]
    live_summary = None
    if live_client is not None:
        live_summary = summary(live)
        correct = lambda item: not (set(item["failures"]) - {"evidence_query", "evidence_coverage"})
        live_summary.update(
            correctness_percent=_percent(sum(map(correct, live)), len(live)),
            templates_correct=len({item["template"] for item in live if correct(item)}
                                  - {item["template"] for item in live if not correct(item)}),
            templates_attempted=len({item["template"] for item in live}),
            empty_results_correct=sum(item["execution_status"] == "empty_result" and correct(item) for item in live),
            evidence_cases_verified=sum(item.get("evidence_status") == "verified" for item in live),
        )
    routing_summary = summary(routes)
    routing_summary["accuracy_by_check"] = {
        name: _percent(len(routes) - routing_summary["failure_categories"].get(name, 0), len(routes))
        for name in ("intent", "metric", "entities", "template", "parameters", "status")
    }
    return {
        "validation_scope": "Complete ordered rows and actual Neo4j columns on the listed bindings. Rule-mode routing is scored offline.",
        "graph_intent_coverage": dict(Counter(c["expected_intent"] for c in cases if c["expected_template"])),
        "routing": routing_summary, "csv_fixture_failures": csv_failed,
        "routing_cases": routes, "live": live_summary, "live_cases": live,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true", help="Use the configured Neo4j database for read-only evaluation")
    cli.add_argument("--output", type=Path, help="Save JSON results to this path")
    args = cli.parse_args()
    if args.live:
        with Neo4jReadOnlyClient(allow_development=True) as client:
            report = evaluate_cases(live_client=client)
    else:
        report = evaluate_cases()
    payload = json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False)
    if args.output:
        with args.output.open("w", encoding="utf-8") as stream:
            stream.write(payload + "\n")
        print(json.dumps({key: value for key, value in report.items() if not key.endswith("_cases")}, indent=2))
    else:
        print(payload)
    return int(bool(report["routing"]["failed_ids"] or report["csv_fixture_failures"]
                    or (report["live"] and report["live"]["failed_ids"])))


if __name__ == "__main__":
    raise SystemExit(main())
