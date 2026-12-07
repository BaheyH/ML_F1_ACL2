"""Summarize real LLM records and prepare the required two-rater sheet.

Automated numeric checks are review hints, not correctness or faithfulness
scores. The two human fluency ratings and causal-language flags stay blank.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.evaluate_llms import usage_summary
from milestone3.src.grounded_answer import NO_DATA, OUT_OF_SCOPE
from milestone3.src.llm_models import (
    DEFAULT_MODEL_IDS, DEFAULT_PROVIDER, MODEL_IDS_BY_PROVIDER, model_ids_for,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECORDS = ROOT / "evaluation" / "results" / "llm_real_records.jsonl"
DEFAULT_SUMMARY = ROOT / "evaluation" / "results" / "llm_auto_summary.json"
DEFAULT_SHEET = ROOT / "evaluation" / "results" / "llm_human_ratings.csv"
GROQ_RECORDS = ROOT / "evaluation" / "results" / "groq_llm_records.jsonl"
GROQ_SUMMARY = ROOT / "evaluation" / "results" / "groq_llm_auto_summary.json"
GROQ_SHEET = ROOT / "evaluation" / "results" / "groq_llm_human_ratings.csv"
GRAPH_INTENTS = (
    "driver_season_performance", "driver_circuit_performance",
    "constructor_performance", "head_to_head", "race_results",
    "circuit_facts", "qualifying_performance", "grid_position_gains",
    "pit_stops_strategy", "season_and_history",
)
STYLES = ("zero_shot", "few_shot")
NUMBER = re.compile(r"(?<![A-Za-z0-9])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z0-9])")
RATING_COLUMNS = (
    "case_id", "intent", "question", "model_id", "prompt_style",
    "retrieved_rows_json", "scope", "answer", "api_error",
    "unsupported_number_review_hint", "correctness_yes_no", "faithfulness_yes_no",
    "causal_rater_1_yes_no", "causal_rater_2_yes_no",
    "fluency_rater_1_1_to_5", "fluency_rater_2_1_to_5", "review_notes",
)


def load_records(path: Path) -> list[dict[str, Any]]:
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    keys = [(item["case_id"], item["model_id"], item["prompt_style"]) for item in records]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate model/style/case records; resolve attempts before scoring")
    return records


def numeric_tokens(value: Any) -> set[str]:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return {match.group().replace(",", "") for match in NUMBER.finditer(text)}


def unsupported_numbers(record: Mapping[str, Any]) -> list[str]:
    if record["error"] or record["prompt"] is None:
        return []
    allowed = numeric_tokens({
        "question": record["question"], "entities": record["entities"],
        "rows": record["retrieved_rows"], "scope": record["scope"],
    })
    return sorted(numeric_tokens(record["answer"]) - allowed)


def summarize(
    records: Sequence[Mapping[str, Any]], qa_cases: Sequence[Mapping[str, Any]],
    *, rating_style: str = "zero_shot", model_ids: Sequence[str] = DEFAULT_MODEL_IDS,
) -> dict[str, Any]:
    if rating_style not in STYLES:
        raise ValueError("Unknown rating prompt style")
    if len(model_ids) < 3 or len(set(model_ids)) != len(model_ids):
        raise ValueError("Need at least three distinct models")
    qa_by_id = {case["id"]: case for case in qa_cases}
    eligible = [case for case in qa_cases if case["expected_status"] in
                {"success", "empty_result", "out_of_scope"}]
    seen = {(item["case_id"], item["model_id"], item["prompt_style"]) for item in records}
    expected = {(case["id"], model, style) for case in eligible
                for model in model_ids for style in STYLES}
    unknown = seen - expected
    if unknown:
        raise ValueError(f"Unexpected answer records: {len(unknown)}")
    contexts: dict[str, tuple[str, str]] = {}
    for item in records:
        case_id = item["case_id"]
        context = (
            json.dumps(item["retrieved_rows"], sort_keys=True), item["scope"],
        )
        if case_id in contexts and contexts[case_id] != context:
            raise ValueError(f"Models saw different retrieved context for {case_id}")
        contexts[case_id] = context
    by_status = Counter(qa_by_id[item["case_id"]]["expected_status"] for item in records)
    api_errors = [item for item in records if item["error"]]
    answered = [item for item in records if item["prompt"] is not None and not item["error"]]
    rating_expected = {(case_id, model, rating_style)
                       for case_id in selected_rating_case_ids(qa_cases)
                       for model in model_ids}
    rating_answered = rating_expected & {
        (item["case_id"], item["model_id"], item["prompt_style"])
        for item in answered
    }
    refusal = [item for item in records if qa_by_id[item["case_id"]]["expected_status"] == "out_of_scope"]
    empty = [item for item in records if qa_by_id[item["case_id"]]["expected_status"] == "empty_result"]
    numeric_flags = [
        {"case_id": item["case_id"], "model_id": item["model_id"],
         "prompt_style": item["prompt_style"], "candidate_numbers": unsupported_numbers(item)}
        for item in answered if unsupported_numbers(item)
    ]
    return {
        "scope": "Automated collection and review hints; no claimed answer correctness or faithfulness score.",
        "model_ids": list(model_ids),
        "eligible_qa_cases": len(eligible),
        "expected_records": len(expected),
        "saved_records": len(records),
        "complete": seen == expected,
        "provider_complete": seen == expected and not api_errors,
        "rating_style": rating_style,
        "rating_question_count": 40,
        "rating_expected_answers": len(rating_expected),
        "rating_successful_answers": len(rating_answered),
        "rating_complete": rating_answered == rating_expected,
        "missing_records": len(expected - seen),
        "records_by_expected_status": dict(by_status),
        "provider_answers": len(answered),
        "api_error_count": len(api_errors),
        "api_errors_by_model": dict(Counter(item["model_id"] for item in api_errors)),
        "out_of_scope_refusal": {
            "correct": sum(item["answer"] == OUT_OF_SCOPE and item["prompt"] is None for item in refusal),
            "total": len(refusal), "measures": "application refusal; no model call",
        },
        "empty_result_handling": {
            "correct": sum(item["answer"] == NO_DATA and item["prompt"] is None for item in empty),
            "total": len(empty), "measures": "application fallback; no model call",
        },
        "unsupported_numeric_review_hints": numeric_flags,
        "latency_and_tokens": usage_summary(records),
    }


def selected_rating_case_ids(qa_cases: Sequence[Mapping[str, Any]]) -> list[str]:
    """Take four unique questions per graph intent: forty questions total."""
    chosen: dict[str, list[str]] = defaultdict(list)
    for case in qa_cases:
        intent = case["expected_intent"]
        if intent in GRAPH_INTENTS and len(chosen[intent]) < 4:
            chosen[intent].append(case["id"])
    if any(len(chosen[intent]) != 4 for intent in GRAPH_INTENTS):
        raise ValueError("Need four QA questions per graph intent for the rating sheet")
    return [case_id for intent in GRAPH_INTENTS for case_id in chosen[intent]]


def rating_rows(
    records: Sequence[Mapping[str, Any]], qa_cases: Sequence[Mapping[str, Any]],
    *, style: str = "zero_shot", partial: bool = False,
    model_ids: Sequence[str] = DEFAULT_MODEL_IDS,
) -> list[dict[str, Any]]:
    if style not in STYLES:
        raise ValueError("Unknown rating prompt style")
    by_key = {(item["case_id"], item["model_id"], item["prompt_style"]): item for item in records}
    rows = []
    for case_id in selected_rating_case_ids(qa_cases):
        for model in model_ids:
            key = (case_id, model, style)
            if partial and (key not in by_key or by_key[key]["error"]):
                continue
            if key not in by_key:
                raise ValueError(f"Rating sheet needs missing record {key}")
            item = by_key[key]
            if item["error"]:
                raise ValueError(f"Rating sheet needs a model answer for {key}")
            rows.append({
                "case_id": case_id, "intent": item["intent"],
                "question": item["question"], "model_id": model,
                "prompt_style": style,
                "retrieved_rows_json": json.dumps(item["retrieved_rows"], ensure_ascii=False),
                "scope": item["scope"], "answer": item["answer"],
                "api_error": item["error"] or "",
                "unsupported_number_review_hint": "; ".join(unsupported_numbers(item)),
                "correctness_yes_no": "", "faithfulness_yes_no": "",
                "causal_rater_1_yes_no": "", "causal_rater_2_yes_no": "",
                "fluency_rater_1_1_to_5": "",
                "fluency_rater_2_1_to_5": "", "review_notes": "",
            })
    return rows


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--provider", choices=tuple(MODEL_IDS_BY_PROVIDER), default=DEFAULT_PROVIDER)
    cli.add_argument("--records", type=Path)
    cli.add_argument("--summary", type=Path)
    cli.add_argument("--sheet", type=Path)
    cli.add_argument("--partial-sheet", type=Path,
                     help="Optional review sheet with only successful answers so far")
    cli.add_argument("--rating-style", choices=STYLES, default="zero_shot")
    args = cli.parse_args()
    model_ids = model_ids_for(args.provider)
    records_path = args.records or (GROQ_RECORDS if args.provider == "groq" else DEFAULT_RECORDS)
    summary_path = args.summary or (GROQ_SUMMARY if args.provider == "groq" else DEFAULT_SUMMARY)
    sheet_path = args.sheet or (GROQ_SHEET if args.provider == "groq" else DEFAULT_SHEET)
    records = load_records(records_path)
    qa_cases = load_cases()
    summary = summarize(records, qa_cases, rating_style=args.rating_style, model_ids=model_ids)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Records: {summary['saved_records']}/{summary['expected_records']}; "
          f"provider answers: {summary['provider_answers']}; API errors: {summary['api_error_count']}")
    if args.partial_sheet:
        if args.partial_sheet.exists():
            raise FileExistsError(f"Preserve existing human ratings: {args.partial_sheet}")
        partial_rows = rating_rows(records, qa_cases, style=args.rating_style,
                                   partial=True, model_ids=model_ids)
        with args.partial_sheet.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=RATING_COLUMNS)
            writer.writeheader()
            writer.writerows(partial_rows)
        print(f"Partial rating sheet: {len(partial_rows)} valid answers")
    if not summary["rating_complete"]:
        print("Full rating sheet awaits the remaining model answers for its selected style.")
        return 1
    if sheet_path.exists():
        raise FileExistsError(f"Rating sheet already exists; preserve human ratings: {sheet_path}")
    rows = rating_rows(records, qa_cases, style=args.rating_style, model_ids=model_ids)
    with sheet_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=RATING_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Rating sheet: {len(rows)} answer rows across 40 questions -> {sheet_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
