"""Validate saved answer-level correctness/faithfulness reviews and summarize them.

The CSV labels are review judgments, not values inferred from a token scan.
Every label is tied to the exact saved answer text by a SHA-256 digest.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LABELS = ROOT / "evaluation" / "results" / "groq_llm_quality_labels.csv"
DEFAULT_SUMMARY = ROOT / "evaluation" / "results" / "groq_llm_quality_summary.json"
LABEL_FIELDS = (
    "case_id", "model_id", "prompt_style", "answer_sha256",
    "correctness_yes_no", "faithfulness_yes_no", "review_notes",
)


def answer_key(record: Mapping[str, Any]) -> tuple[str, str, str]:
    return record["case_id"], record["model_id"], record["prompt_style"]


def answer_hash(answer: str) -> str:
    return hashlib.sha256(answer.encode("utf-8")).hexdigest()


def load_labels(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != LABEL_FIELDS:
            raise ValueError("Quality label CSV has unexpected columns")
        return list(reader)


def summarize_quality(
    records: Sequence[Mapping[str, Any]], labels: Sequence[Mapping[str, str]],
    *, expected_count: int,
) -> dict[str, Any]:
    answers = [record for record in records if record.get("prompt") is not None
               and not record.get("error") and record.get("answer")]
    if len(answers) != expected_count:
        raise ValueError(f"Expected {expected_count} genuine model answers, found {len(answers)}")
    record_map = {answer_key(record): record for record in answers}
    label_map = {answer_key(label): label for label in labels}
    if len(record_map) != len(answers) or len(label_map) != len(labels):
        raise ValueError("Duplicate answer or quality label key")
    if record_map.keys() != label_map.keys():
        missing = record_map.keys() - label_map.keys()
        extra = label_map.keys() - record_map.keys()
        raise ValueError(f"Quality labels do not match saved answers: {len(missing)} missing, {len(extra)} extra")

    grouped: dict[tuple[str, str], list[Mapping[str, str]]] = defaultdict(list)
    reviewed = []
    for key, record in record_map.items():
        label = label_map[key]
        if label["answer_sha256"] != answer_hash(record["answer"]):
            raise ValueError(f"Answer text changed after review: {key}")
        for field in ("correctness_yes_no", "faithfulness_yes_no"):
            if label[field] not in {"yes", "no"}:
                raise ValueError(f"Missing or invalid {field}: {key}")
        if "no" in (label["correctness_yes_no"], label["faithfulness_yes_no"]) \
                and not label["review_notes"].strip():
            raise ValueError(f"A failed answer needs an evidence note: {key}")
        grouped[(key[1], key[2])].append(label)
        reviewed.append(label)

    def tally(items: Sequence[Mapping[str, str]]) -> dict[str, int | float]:
        count = len(items)
        correct = sum(item["correctness_yes_no"] == "yes" for item in items)
        faithful = sum(item["faithfulness_yes_no"] == "yes" for item in items)
        return {
            "answers": count,
            "correct": correct,
            "correctness_rate": correct / count,
            "faithful": faithful,
            "faithfulness_rate": faithful / count,
        }

    return {
        "scope": "Reviewed answer correctness and faithfulness against frozen question, rows, and scope; exact decimal spelling is reported separately by the exact-fact audit.",
        "overall": tally(reviewed),
        "by_model_style": [
            {"model_id": model, "prompt_style": style, **tally(items)}
            for (model, style), items in sorted(grouped.items())
        ],
        "failed_items": [
            {"case_id": item["case_id"], "model_id": item["model_id"],
             "prompt_style": item["prompt_style"],
             "correctness": item["correctness_yes_no"],
             "faithfulness": item["faithfulness_yes_no"],
             "review_notes": item["review_notes"]}
            for item in reviewed if "no" in
            (item["correctness_yes_no"], item["faithfulness_yes_no"])
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=GROQ_RECORDS)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--expected-count", type=int, default=270)
    args = parser.parse_args()
    summary = summarize_quality(load_records(args.records), load_labels(args.labels),
                                expected_count=args.expected_count)
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    overall = summary["overall"]
    print(f"Reviewed {overall['answers']} answers: correctness {overall['correct']}, "
          f"faithfulness {overall['faithful']}")


if __name__ == "__main__":
    main()
