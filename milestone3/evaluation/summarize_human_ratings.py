"""Validate the qualitative sheet and insert completed scores into the report."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Mapping, Sequence

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import selected_rating_case_ids
from milestone3.src.llm_models import (
    DEFAULT_MODEL_IDS, DEFAULT_PROVIDER, MODEL_IDS_BY_PROVIDER, model_ids_for,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SHEET = ROOT / "evaluation" / "results" / "llm_human_ratings.csv"
DEFAULT_SUMMARY = ROOT / "evaluation" / "results" / "llm_human_summary.json"
GROQ_SHEET = ROOT / "evaluation" / "results" / "groq_llm_human_ratings.csv"
GROQ_SUMMARY = ROOT / "evaluation" / "results" / "groq_llm_human_summary.json"
DEFAULT_REPORT = ROOT / "docs" / "report.md"
START = "<!-- BEGIN LLM HUMAN RATINGS -->"
END = "<!-- END LLM HUMAN RATINGS -->"
YES_NO_COLUMNS = (
    "correctness_yes_no", "faithfulness_yes_no",
    "causal_rater_1_yes_no", "causal_rater_2_yes_no",
)
FLUENCY_COLUMNS = ("fluency_rater_1_1_to_5", "fluency_rater_2_1_to_5")


def _yes_no(value: str, column: str) -> bool | None:
    value = value.strip().lower()
    if not value:
        return None
    if value not in {"yes", "no"}:
        raise ValueError(f"{column} must be yes or no")
    return value == "yes"


def _fluency(value: str, column: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if value not in {"1", "2", "3", "4", "5"}:
        raise ValueError(f"{column} must be an integer from 1 to 5")
    return int(value)


def summarize_ratings(
    rows: Sequence[Mapping[str, str]], *, rating_style: str = "zero_shot",
    model_ids: Sequence[str] = DEFAULT_MODEL_IDS,
) -> dict[str, Any]:
    """Only emit final group metrics after every expected answer is rated."""
    if rating_style not in {"zero_shot", "few_shot"}:
        raise ValueError("Unknown rating prompt style")
    expected = {(case_id, model) for case_id in selected_rating_case_ids(load_cases())
                for model in model_ids}
    seen: set[tuple[str, str]] = set()
    parsed: list[dict[str, Any]] = []
    for row in rows:
        key = (row["case_id"], row["model_id"])
        if key not in expected or key in seen or row["prompt_style"] != rating_style:
            raise ValueError(f"Unexpected, duplicate, or wrong-style rating row: {key}")
        if row["api_error"].strip() or not row["answer"].strip():
            raise ValueError(f"Rating row lacks a genuine model answer: {key}")
        seen.add(key)
        values = {name: _yes_no(row[name], name) for name in YES_NO_COLUMNS}
        values.update({name: _fluency(row[name], name) for name in FLUENCY_COLUMNS})
        parsed.append({"model_id": row["model_id"], **values})
    rated = [item for item in parsed if all(item[name] is not None
                                            for name in YES_NO_COLUMNS + FLUENCY_COLUMNS)]
    complete = seen == expected and len(rated) == len(expected)
    result: dict[str, Any] = {
        "rating_style": rating_style,
        "expected_answers": len(expected),
        "present_answers": len(seen),
        "fully_rated_answers": len(rated),
        "complete": complete,
        "models": [],
    }
    if not complete:
        return result
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in rated:
        by_model[item["model_id"]].append(item)
    for model in model_ids:
        items = by_model[model]
        result["models"].append({
            "model_id": model,
            "answers": len(items),
            "correctness_yes": sum(item["correctness_yes_no"] for item in items),
            "faithfulness_yes": sum(item["faithfulness_yes_no"] for item in items),
            "mean_fluency_rater_1": mean(item["fluency_rater_1_1_to_5"] for item in items),
            "mean_fluency_rater_2": mean(item["fluency_rater_2_1_to_5"] for item in items),
            "mean_fluency_both": mean(
                value for item in items for value in
                (item["fluency_rater_1_1_to_5"], item["fluency_rater_2_1_to_5"])
            ),
            "causal_flag_either_rater": sum(
                item["causal_rater_1_yes_no"] or item["causal_rater_2_yes_no"]
                for item in items
            ),
            "causal_flag_agreement": sum(
                item["causal_rater_1_yes_no"] == item["causal_rater_2_yes_no"]
                for item in items
            ),
        })
    return result


def report_section(
    summary: Mapping[str, Any], *,
    source_link: str = "../evaluation/results/llm_human_ratings.csv",
) -> str:
    if not summary["complete"]:
        raise ValueError("Cannot write incomplete human ratings as final results")
    lines = [
        "## LLM qualitative ratings",
        "",
        f"Two raters independently scored {summary['expected_answers']} {summary['rating_style']} "
        "answers to 40 questions, covering every compared model. Fluency uses 1–5; "
        "the causal flag counts an answer when either rater marked yes.",
        "",
        "| Model | Answers | Correct | Faithful | Mean fluency (two raters) | Causal flags | Causal-flag agreement |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in summary["models"]:
        lines.append(
            f"| `{item['model_id']}` | {item['answers']} | {item['correctness_yes']}/{item['answers']} "
            f"| {item['faithfulness_yes']}/{item['answers']} | {item['mean_fluency_both']:.2f}/5 "
            f"| {item['causal_flag_either_rater']}/{item['answers']} "
            f"| {item['causal_flag_agreement']}/{item['answers']} |"
        )
    lines += [
        "",
        f"Source: [completed human ratings]({source_link}). "
        "Correctness and faithfulness were checked against the retrieved rows; "
        "fluency and causal language were scored independently by two people.",
    ]
    return "\n".join(lines)


def insert_report_section(report_path: Path, section: str) -> None:
    existing = report_path.read_text(encoding="utf-8")
    block = f"{START}\n{section}\n{END}"
    if START in existing or END in existing:
        if existing.count(START) != 1 or existing.count(END) != 1:
            raise ValueError("Report rating markers are malformed")
        before, rest = existing.split(START, 1)
        _, after = rest.split(END, 1)
        updated = before + block + after
    else:
        updated = existing.rstrip() + "\n\n" + block + "\n"
    report_path.write_text(updated, encoding="utf-8")


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--provider", choices=tuple(MODEL_IDS_BY_PROVIDER), default=DEFAULT_PROVIDER)
    cli.add_argument("--sheet", type=Path)
    cli.add_argument("--summary", type=Path)
    cli.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    cli.add_argument("--rating-style", choices=("zero_shot", "few_shot"), default="zero_shot")
    cli.add_argument("--update-report", action="store_true")
    args = cli.parse_args()
    sheet_path = args.sheet or (GROQ_SHEET if args.provider == "groq" else DEFAULT_SHEET)
    summary_path = args.summary or (GROQ_SUMMARY if args.provider == "groq" else DEFAULT_SUMMARY)
    with sheet_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    summary = summarize_ratings(rows, rating_style=args.rating_style,
                                model_ids=model_ids_for(args.provider))
    summary["provider"] = args.provider
    print(f"Rated {summary['fully_rated_answers']}/{summary['expected_answers']} answers; "
          f"present: {summary['present_answers']}")
    if not summary["complete"]:
        print("No final scores written: the sheet is incomplete.")
        return 1
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.update_report:
        source_link = f"../evaluation/results/{sheet_path.name}"
        insert_report_section(args.report, report_section(summary, source_link=source_link))
        print(f"Updated report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
