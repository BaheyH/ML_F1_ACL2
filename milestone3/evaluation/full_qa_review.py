"""Prepare and persist independent human reviews of all graph LLM answers.

The 18 application-handled empty/refusal records are deliberately excluded.
No rating is inferred from a numeric review hint or another rater's work.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Mapping, Sequence

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records
from milestone3.src.llm_models import GROQ_MODEL_IDS


RESULTS = Path(__file__).resolve().parent / "results"
RATING_FIELDS = ("fluency", "causal_language")
ASSIGNMENT_PATH = RESULTS / "groq_qa_rater_assignments.csv"


def item_key(item: Mapping[str, Any]) -> str:
    return "|".join((item["case_id"], item["model_id"], item["prompt_style"]))


def item_hash(item: Mapping[str, Any]) -> str:
    source = {name: item[name] for name in (
        "case_id", "model_id", "prompt_style", "question", "retrieved_rows", "scope", "answer"
    )}
    encoded = json.dumps(source, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def review_items(
    records: Sequence[Mapping[str, Any]],
    cases: Sequence[Mapping[str, Any]],
    model_ids: Sequence[str] = GROQ_MODEL_IDS,
) -> list[dict[str, Any]]:
    """Require every model/style answer for each successful graph QA case."""
    answer_cases = [case for case in cases if case["expected_status"] == "success"]
    expected = {(case["id"], model, style) for case in answer_cases
                for model in model_ids for style in ("zero_shot", "few_shot")}
    chosen: dict[tuple[str, str, str], dict[str, Any]] = {}
    for raw in records:
        key = (raw["case_id"], raw["model_id"], raw["prompt_style"])
        if key not in expected:
            continue
        if key in chosen:
            raise ValueError(f"Duplicate answer record: {key}")
        if raw.get("error") or raw.get("used_fallback") or not raw.get("prompt") or not raw.get("answer"):
            raise ValueError(f"Missing genuine model answer: {key}")
        chosen[key] = dict(raw)
    if set(chosen) != expected:
        raise ValueError(f"Expected {len(expected)} graph answers; found {len(chosen)}")
    return [chosen[(case["id"], model, style)] for case in answer_cases
            for model in model_ids for style in ("zero_shot", "few_shot")]


def load_groq_items() -> list[dict[str, Any]]:
    return review_items(load_records(GROQ_RECORDS), load_cases())


def assignment_map(
    items: Sequence[Mapping[str, Any]], cases: Sequence[Mapping[str, Any]],
) -> dict[int, set[str]]:
    """Assign every answer once: 45 question/style groups per rater."""
    if len(items) != 270:
        raise ValueError("Expected 270 graph answers")
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for item in items:
        groups[(item["case_id"], item["prompt_style"])].append(item)
    if len(groups) != 90 or any(len(group) != 3 for group in groups.values()):
        raise ValueError("Expected 90 question/style groups of three models")
    intent_by_case = {case["id"]: case["expected_intent"] for case in cases}
    ordered_groups = sorted(groups, key=lambda key: (intent_by_case[key[0]], key[1], key[0]))
    assignments: dict[int, set[str]] = {1: set(), 2: set()}
    for index, group_key in enumerate(ordered_groups):
        assignments[1 + index % 2].update(item_key(item) for item in groups[group_key])
    if (len(assignments[1]) != 135 or len(assignments[2]) != 135
            or assignments[1] | assignments[2] != {item_key(item) for item in items}
            or assignments[1] & assignments[2]):
        raise ValueError("Rater assignment failed coverage or balance checks")
    return assignments


def assigned_items(
    items: Sequence[Mapping[str, Any]], rater: int,
    cases: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    keys = assignment_map(items, cases if cases is not None else load_cases())[rater]
    return [dict(item) for item in items if item_key(item) in keys]


def assignment_rows(
    items: Sequence[Mapping[str, Any]], cases: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """One row per question and prompt style, with all three models together."""
    assignments = assignment_map(items, cases)
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for item in items:
        groups[(item["case_id"], item["prompt_style"])].append(item)
    rows = []
    for (case_id, style), group in groups.items():
        group_keys = {item_key(item) for item in group}
        raters = [rater for rater in (1, 2) if group_keys <= assignments[rater]]
        if len(group) != 3 or len(raters) != 1:
            raise ValueError("Question/style group is incomplete or split across models")
        rows.append({
            "case_id": case_id, "intent": group[0]["intent"],
            "question": group[0]["question"], "prompt_style": style,
            "model_answers": len(group), "assigned_rater": raters[0],
        })
    return rows


def rating_path(rater: int) -> Path:
    if rater not in (1, 2):
        raise ValueError("Rater must be 1 or 2")
    return RESULTS / f"groq_full_qa_rater_{rater}.json"


def validate_rating(rating: Mapping[str, Any]) -> dict[str, Any]:
    if rating.get("causal_language") not in ("yes", "no"):
        raise ValueError("Causal language must be yes or no")
    if type(rating.get("fluency")) is not int or rating["fluency"] not in range(1, 6):
        raise ValueError("Fluency must be an integer from 1 to 5")
    return {field: rating[field] for field in RATING_FIELDS} | {
        "notes": str(rating.get("notes") or "").strip()
    }


def load_ratings(path: Path, items: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("version") != 1 or not isinstance(payload.get("ratings"), dict):
        raise ValueError("Unrecognized rating file format")
    by_key = {item_key(item): item for item in items}
    ratings: dict[str, dict[str, Any]] = {}
    for key, saved in payload["ratings"].items():
        if key not in by_key or saved.get("source_hash") != item_hash(by_key[key]):
            raise ValueError(f"Rating source changed or is unknown: {key}")
        ratings[key] = {"source_hash": saved["source_hash"], **validate_rating(saved)}
    return ratings


def save_rating(
    path: Path, items: Sequence[Mapping[str, Any]],
    ratings: Mapping[str, Mapping[str, Any]], item: Mapping[str, Any],
    rating: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    key = item_key(item)
    by_key = {item_key(candidate): candidate for candidate in items}
    if key not in by_key or item_hash(item) != item_hash(by_key[key]):
        raise ValueError("Answer is not in the frozen review set")
    if path.exists() and load_ratings(path, items) != ratings:
        raise ValueError("Ratings changed in another tab; reload before saving")
    updated = {name: dict(value) for name, value in ratings.items()}
    updated[key] = {"source_hash": item_hash(item), **validate_rating(rating)}
    payload = {"version": 1, "ratings": updated}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", suffix=".tmp",
                                         prefix=path.stem + "_", dir=path.parent,
                                         delete=False) as stream:
            temporary = stream.name
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return updated


def summarize_ratings(
    items: Sequence[Mapping[str, Any]],
    first: Mapping[str, Mapping[str, Any]],
    second: Mapping[str, Mapping[str, Any]],
    cases: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Summarize each rater's distinct, assigned answers."""
    assignments = assignment_map(items, cases if cases is not None else load_cases())
    if set(first) - assignments[1] or set(second) - assignments[2]:
        raise ValueError("Ratings contain an answer outside the rater's assignment")
    result: dict[str, Any] = {
        "unique_answers": len(items),
        "rater_1_expected": len(assignments[1]),
        "rater_2_expected": len(assignments[2]),
        "rater_1_complete": len(first),
        "rater_2_complete": len(second),
        "complete": set(first) == assignments[1] and set(second) == assignments[2],
    }
    if not result["complete"]:
        return result
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for item in items:
        groups[(item["model_id"], item["prompt_style"])].append(item_key(item))
    metrics = []
    for (model, style), group_keys in groups.items():
        rater_1_keys = [key for key in group_keys if key in assignments[1]]
        rater_2_keys = [key for key in group_keys if key in assignments[2]]
        metrics.append({
            "model_id": model, "prompt_style": style, "answers": len(group_keys),
            "rater_1_answers": len(rater_1_keys),
            "rater_2_answers": len(rater_2_keys),
            "mean_fluency_rater_1": mean(first[key]["fluency"] for key in rater_1_keys),
            "mean_fluency_rater_2": mean(second[key]["fluency"] for key in rater_2_keys),
            "mean_fluency_all_ratings": mean(
                [first[key]["fluency"] for key in rater_1_keys]
                + [second[key]["fluency"] for key in rater_2_keys]
            ),
            "causal_flag_count": sum(
                (key in first and first[key]["causal_language"] == "yes")
                or (key in second and second[key]["causal_language"] == "yes")
                for key in group_keys
            ),
        })
    result["model_style_metrics"] = metrics
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-summary", action="store_true",
                        help="Write paired human metrics when both raters finish")
    parser.add_argument("--write-assignments", action="store_true",
                        help="Write the deterministic question/style assignment CSV")
    args = parser.parse_args()
    items = load_groq_items()
    print(f"Graph model answers ready for review: {len(items)}")
    by_rater = {}
    for rater in (1, 2):
        assignment = assigned_items(items, rater)
        ratings = load_ratings(rating_path(rater), assignment)
        by_rater[rater] = ratings
        print(f"Rater {rater}: {len(ratings)}/{len(assignment)} complete")
    if args.write_assignments:
        with ASSIGNMENT_PATH.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=(
                "case_id", "intent", "question", "prompt_style",
                "model_answers", "assigned_rater",
            ))
            writer.writeheader()
            writer.writerows(assignment_rows(items, load_cases()))
        print(f"Assignments written: {ASSIGNMENT_PATH}")
    if args.write_summary:
        summary = summarize_ratings(items, by_rater[1], by_rater[2])
        if not summary["complete"]:
            raise SystemExit("Both raters must finish before a quality summary can be written")
        destination = RESULTS / "groq_full_qa_human_summary.json"
        destination.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        print(f"Summary written: {destination}")
