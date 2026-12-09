"""Reproducible deterministic checks for the saved Groq LLM comparison.

Exact fact coverage is a narrow, objective check, not a full semantic
correctness or faithfulness judgment. Flagged answers need row-level review.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import (
    GROQ_RECORDS, load_records, summarize, unsupported_numbers,
)
from milestone3.src.llm_models import GROQ_MODEL_IDS


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT.parent / "milestone1" / "data" / "raw"
DEFAULT_REPORT = ROOT / "evaluation" / "results" / "groq_llm_exact_fact_audit.json"
DEFAULT_FLAGS = ROOT / "evaluation" / "results" / "groq_llm_exact_fact_flags.csv"
PREDICTION_RECORDS = ROOT / "evaluation" / "results" / "groq_prediction_explanations.jsonl"

FEATURE_ALIASES = {
    "grid": ("grid position",),
    "driver_career_starts": ("number of career starts", "driver career starts"),
}

# Only answer-bearing fields are checked. IDs, support counts, and other
# contextual columns are not required unless the question asks for them.
REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "driver_season_points": ("driver_name", "total_points"),
    "driver_season_wins": ("driver_name", "wins"),
    "driver_season_podiums": ("driver_name", "podiums"),
    "driver_season_average_finish": ("driver_name", "average_finish"),
    "driver_circuit_wins": ("driver_name", "wins"),
    "driver_circuit_podiums": ("driver_name", "podiums"),
    "driver_circuit_average_finish": ("driver_name", "average_finish"),
    "driver_circuit_starts": ("driver_name", "starts"),
    "constructor_points": ("constructor_name", "total_points"),
    "constructor_wins": ("constructor_name", "wins"),
    "constructor_podiums": ("constructor_name", "podiums"),
    "constructor_reliability": ("constructor_name", "reliability"),
    "head_to_head_race_finishes": ("driver_a_name", "driver_b_name", "driver_a_ahead", "driver_b_ahead"),
    "head_to_head_qualifying": ("driver_a_name", "driver_b_name", "driver_a_ahead", "driver_b_ahead"),
    "race_winner": ("driver_name",),
    "race_podium": ("driver_name",),
    "race_top_10": ("driver_name",),
    "race_classification": ("driver_name",),
    "circuit_location": ("location", "country"),
    "circuit_altitude": ("altitude_metres",),
    "circuit_race_count": ("race_count",),
    "circuit_country": ("country",),
    "qualifying_pole": ("driver_name",),
    "qualifying_positions": ("driver_name",),
    "qualifying_q3_appearances": ("driver_name", "q3_appearances"),
    "qualifying_q_times": ("driver_name", "q1"),
    "grid_largest_gain": ("driver_name", "positions_change"),
    "grid_driver_gain": ("driver_name", "positions_change"),
    "grid_largest_loss": ("driver_name", "positions_change"),
    "pit_fastest": ("driver_name", "duration"),
    "pit_driver_count": ("driver_name", "pit_stop_count"),
    "pit_average_count": ("average_pit_stop_count",),
    "pit_driver_stops": ("lap", "duration"),
    "season_driver_count": ("driver_count",),
    "season_team_count": ("team_count",),
    "season_points_leader": ("driver_name", "total_points"),
    "season_team_changes": ("driver_name", "end_constructor_name"),
}


def _normalized(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", str(value))
    for dash in ("−", "‐", "‑", "–", "—"):
        normalized = normalized.replace(dash, "-")
    return " ".join(normalized.split()).casefold()


def has_literal(answer: str, value: Any) -> bool:
    """Match complete numbers and multiword names despite Markdown spacing."""
    if value is None:
        return True
    normalized_answer = _normalized(answer)
    target = _normalized(value)
    if not target:
        return True
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(re.search(r"(?<![\w.])" + re.escape(target) + r"(?![\w]|[.,]\d)",
                              normalized_answer))
    return target in normalized_answer


def exact_required_facts(
    answer: str, template: str, rows: Sequence[Mapping[str, Any]],
) -> tuple[int, int, list[str]]:
    if template not in REQUIRED_FIELDS:
        raise ValueError(f"No declared answer-field policy for {template}")
    atoms = {(field, row[field]) for row in rows for field in REQUIRED_FIELDS[template]
             if row.get(field) is not None}
    missing = [f"{field}={value}" for field, value in sorted(atoms, key=lambda pair: (pair[0], str(pair[1])))
               if not has_literal(answer, value)]
    return len(atoms) - len(missing), len(atoms), missing


def known_entity_names() -> set[str]:
    """Versioned M1 names provide review hints, not an exhaustive NER oracle."""
    names = set()
    for filename, columns in (
        ("drivers.csv", ("forename", "surname")),
        ("constructors.csv", ("name",)),
        ("circuits.csv", ("name",)),
        ("races.csv", ("name",)),
    ):
        with (RAW / filename).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                name = " ".join(row[column] for column in columns).strip()
                if len(name) >= 5:
                    names.add(name)
    return names


def extra_entity_name_hints(record: Mapping[str, Any], names: set[str]) -> list[str]:
    context = json.dumps({
        "question": record["question"], "rows": record["retrieved_rows"],
        "scope": record["scope"], "entities": record["entities"],
    }, ensure_ascii=False)
    return sorted(name for name in names if has_literal(record["answer"], name)
                  and not has_literal(context, name))


def audit_records(
    records: Sequence[Mapping[str, Any]], cases: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    by_id = {case["id"]: case for case in cases}
    expected_templates = {case["expected_template"] for case in cases
                          if case["expected_status"] == "success"}
    if expected_templates - REQUIRED_FIELDS.keys():
        raise ValueError(f"Missing template policies: {expected_templates - REQUIRED_FIELDS.keys()}")
    summary = summarize(records, cases, model_ids=GROQ_MODEL_IDS)
    if not summary["provider_complete"] or summary["provider_answers"] != 270:
        raise ValueError("Expected the completed 270-answer Groq baseline")
    audits = []
    names = known_entity_names()
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        case = by_id[record["case_id"]]
        if case["expected_status"] != "success":
            continue
        found, total, missing = exact_required_facts(
            record["answer"], case["expected_template"], record["retrieved_rows"]
        )
        audit = {
            "case_id": record["case_id"], "intent": record["intent"],
            "model_id": record["model_id"], "prompt_style": record["prompt_style"],
            "required_facts_found": found, "required_facts_total": total,
            "all_required_facts_literal": not missing,
            "missing_required_facts": missing,
            "unsupported_number_review_hints": unsupported_numbers(record),
            "extra_entity_name_review_hints": extra_entity_name_hints(record, names),
        }
        audits.append(audit)
        groups[(record["model_id"], record["prompt_style"])].append(audit)
    report = {
        "scope": "Deterministic exact-fact coverage plus numeric and known-name review hints; not semantic correctness or faithfulness scores.",
        "answer_count": len(audits),
        "all_required_facts_literal": sum(item["all_required_facts_literal"] for item in audits),
        "has_numeric_review_hint": sum(bool(item["unsupported_number_review_hints"]) for item in audits),
        "has_entity_name_review_hint": sum(bool(item["extra_entity_name_review_hints"]) for item in audits),
        "by_model_style": [
            {"model_id": model, "prompt_style": style, "answers": len(items),
             "all_required_facts_literal": sum(item["all_required_facts_literal"] for item in items),
             "has_numeric_review_hint": sum(bool(item["unsupported_number_review_hints"]) for item in items),
             "has_entity_name_review_hint": sum(bool(item["extra_entity_name_review_hints"]) for item in items)}
            for (model, style), items in groups.items()
        ],
        "app_out_of_scope_refusal": summary["out_of_scope_refusal"],
        "app_empty_result_handling": summary["empty_result_handling"],
        "latency_and_tokens": summary["latency_and_tokens"],
    }
    return report, audits


def audit_prediction_explanations(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(records) != 30 or len({(item["case_id"], item["model_id"], item["prompt_style"])
                                  for item in records}) != 30:
        raise ValueError("Expected 30 distinct prediction explanation answers")
    checks = []
    for item in records:
        if item.get("error") or not item.get("answer") or len(item["retrieved_rows"]) != 1:
            raise ValueError("Prediction explanation is missing a genuine answer or local row")
        row = item["retrieved_rows"][0]
        top = (row["top_positive_contributors"][0], row["top_negative_contributors"][0])
        answer = item["answer"]
        named = all(any(has_literal(answer, label) for label in
                        (feature["feature"], *FEATURE_ALIASES.get(feature["feature"], ())))
                    for feature in top)
        checks.append({
            "case_id": item["case_id"], "model_id": item["model_id"],
            "prompt_style": item["prompt_style"],
            "exact_probability_threshold_label": (
                has_literal(answer, row["podium_probability"])
                and has_literal(answer, row["decision_threshold"])
                and has_literal(answer, row["predicted_label"])
            ),
            "top_positive_and_negative_features_named": named,
            "top_shap_values_exact": all(has_literal(answer, feature["shap_value"]) for feature in top),
        })
    return {
        "scope": "Literal/alias feature and value checks only; sign interpretation and causal claims require review.",
        "answer_count": len(checks),
        "exact_probability_threshold_label": sum(x["exact_probability_threshold_label"] for x in checks),
        "top_positive_and_negative_features_named": sum(x["top_positive_and_negative_features_named"] for x in checks),
        "top_shap_values_exact": sum(x["top_shap_values_exact"] for x in checks),
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--flags", type=Path, default=DEFAULT_FLAGS)
    args = parser.parse_args()
    report, audits = audit_records(load_records(GROQ_RECORDS), load_cases())
    report["prediction_explanations"] = audit_prediction_explanations(
        load_records(PREDICTION_RECORDS)
    )
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    with args.flags.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=(
            "case_id", "intent", "model_id", "prompt_style", "required_facts_found",
            "required_facts_total", "all_required_facts_literal", "missing_required_facts",
            "unsupported_number_review_hints", "extra_entity_name_review_hints",
        ))
        writer.writeheader()
        writer.writerows({**item,
                          "missing_required_facts": json.dumps(item["missing_required_facts"], ensure_ascii=False),
                          "unsupported_number_review_hints": json.dumps(item["unsupported_number_review_hints"]),
                          "extra_entity_name_review_hints": json.dumps(item["extra_entity_name_review_hints"], ensure_ascii=False)}
                         for item in audits)
    print(f"Exact-fact audit: {report['all_required_facts_literal']}/{report['answer_count']}; "
          f"numeric review hints: {report['has_numeric_review_hint']}")


if __name__ == "__main__":
    main()
