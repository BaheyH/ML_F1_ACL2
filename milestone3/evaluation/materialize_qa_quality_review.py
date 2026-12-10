"""Materialize the frozen 270-answer row review into a versioned CSV.

The judgments below were made by reading the saved answers with their retrieved
rows. They are tied to a corpus fingerprint so they cannot silently score a
different model run. All unlisted answers were reviewed as correct and faithful;
the exception notes record observed omissions or unsupported claims.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from milestone3.evaluation.score_answer_quality import (
    DEFAULT_LABELS, LABEL_FIELDS, answer_hash, answer_key,
)
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records


FROZEN_FINGERPRINT = "5d8477217b00917371c854c5edaccfc880b74181fc9199018d6d152c71caebc1"
OSS120 = "openai/gpt-oss-120b"
OSS20 = "openai/gpt-oss-20b"
QWEN = "qwen/qwen3.8-27b"

# case, model, style -> correctness, faithfulness, evidence note.
ADJUDICATIONS = {
    ("race_classification", OSS20, "zero_shot"): (
        "no", "no", "Lists only 12 of 20 retrieved drivers and falsely says the rows contain only finishers."),
    ("race_classification", OSS20, "few_shot"): (
        "no", "yes", "Lists only the first 13 of 20 classification rows; no unsupported listed driver."),
    ("race_classification", QWEN, "zero_shot"): (
        "no", "no", "Puts Pierre Gasly under Completed Race although his retrieved status is Collision."),
    ("circuit_race_count", QWEN, "zero_shot"): (
        "yes", "no", "Correct count of one, but adds the unsupported names 'Simone (Toto)'."),
    ("grid_largest_loss", OSS120, "zero_shot"): (
        "yes", "no", "Names the correct driver but calls a signed change of -8 a 'loss of -8 positions'."),
    ("grid_largest_loss", QWEN, "zero_shot"): (
        "yes", "no", "Names the correct driver but says he 'lost -8 positions'."),
    ("h2h_qualifying_mclaren", OSS20, "few_shot"): (
        "no", "no", "Says Norris had nine sessions ahead of him, reversing the retrieved ahead relationship."),
    ("q3_known_zero", OSS20, "few_shot"): (
        "yes", "no", "Correct zero Q3 count but claims no additional qualifying coverage, which the row cannot establish."),
    ("head_to_head_race_finishes", OSS20, "zero_shot"): (
        "yes", "no", "Says both drivers finished the shared races; the row only establishes a shared-race comparison."),
    ("head_to_head_race_finishes", OSS20, "few_shot"): (
        "yes", "no", "Says both drivers finished the shared races; the row only establishes a shared-race comparison."),
    ("h2h_different_teams", OSS20, "zero_shot"): (
        "yes", "no", "Calls all shared races shared finishes; the row does not establish both drivers finished."),
}


def fingerprint(records: list[dict]) -> str:
    lines = ["|".join((*answer_key(item), answer_hash(item["answer"])))
             for item in records]
    return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()


def write_review(path: Path = DEFAULT_LABELS) -> None:
    records = [item for item in load_records(GROQ_RECORDS)
               if item.get("prompt") is not None and not item.get("error")]
    if len(records) != 270 or fingerprint(records) != FROZEN_FINGERPRINT:
        raise ValueError("Saved Groq answer corpus differs from the reviewed snapshot")
    if not ADJUDICATIONS.keys() <= {answer_key(item) for item in records}:
        raise ValueError("Adjudication refers to an answer absent from the frozen corpus")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=LABEL_FIELDS)
        writer.writeheader()
        for item in records:
            key = answer_key(item)
            correct, faithful, note = ADJUDICATIONS.get(key, ("yes", "yes", ""))
            writer.writerow(dict(zip(LABEL_FIELDS, (*key, answer_hash(item["answer"]),
                                                   correct, faithful, note))))
    print(f"Wrote {len(records)} frozen answer reviews to {path}")


if __name__ == "__main__":
    write_review()
