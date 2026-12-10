"""Measure the saved zero-shot to few-shot change on identical model/row pairs.

Few-shot examples are the single prompt change. This reuses completed genuine
provider calls, rather than pretending a new prompt variant was run.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from milestone3.evaluation.score_answer_quality import (
    DEFAULT_LABELS, load_labels, summarize_quality,
)
from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records
from milestone3.src.grounded_answer import GroundingContext, build_prompt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "evaluation" / "results" / "groq_fewshot_improvement.json"


def summarize() -> dict:
    records = [item for item in load_records(GROQ_RECORDS) if item.get("prompt")
               and not item.get("error")]
    labels = load_labels(DEFAULT_LABELS)
    summarize_quality(records, labels, expected_count=270)
    by_record = {(item["case_id"], item["model_id"], item["prompt_style"]): item
                 for item in records}
    by_label = {(item["case_id"], item["model_id"], item["prompt_style"]): item
                for item in labels}
    if len(by_record) != 270 or by_record.keys() != by_label.keys():
        raise ValueError("Need 270 paired, reviewed model answers")
    pairs = sorted({(case, model) for case, model, _ in by_record})
    if len(pairs) != 135:
        raise ValueError("Expected 135 case/model pairs")
    transitions = {metric: Counter() for metric in
                   ("correctness_yes_no", "faithfulness_yes_no")}
    for case, model in pairs:
        before = by_record[(case, model, "zero_shot")]
        after = by_record[(case, model, "few_shot")]
        for field in ("question", "intent", "entities", "retrieved_rows", "scope"):
            if before[field] != after[field]:
                raise ValueError(f"Paired contexts differ for {case}/{model}: {field}")
        context = GroundingContext(before["question"], before["intent"],
                                   before["entities"], before["retrieved_rows"],
                                   before["scope"])
        if before["prompt"] != build_prompt(context, style="zero_shot") or \
                after["prompt"] != build_prompt(context, style="few_shot"):
            raise ValueError(f"Unexpected prompt difference for {case}/{model}")
        for metric in transitions:
            transitions[metric][(
                by_label[(case, model, "zero_shot")][metric],
                by_label[(case, model, "few_shot")][metric],
            )] += 1

    def result(metric: str) -> dict:
        counts = transitions[metric]
        return {
            "before_yes": counts[("yes", "yes")] + counts[("yes", "no")],
            "after_yes": counts[("yes", "yes")] + counts[("no", "yes")],
            "fixed": counts[("no", "yes")],
            "regressed": counts[("yes", "no")],
            "persistent_failure": counts[("no", "no")],
        }

    baseline = result("faithfulness_yes_no")
    if result("correctness_yes_no")["before_yes"] <= baseline["before_yes"]:
        raise ValueError("Faithfulness is no longer the weakest zero-shot binary metric")
    return {
        "pair_count": len(pairs),
        "prompt_change": "Added the format-only few-shot examples from grounded_answer._FEW_SHOT; persona, question, entities, retrieved rows, scope, model IDs, and task rules stayed fixed.",
        "weakest_first_run_binary_metric": "faithfulness",
        "correctness": result("correctness_yes_no"),
        "faithfulness": baseline,
        "limits": "Retrospective paired comparison of saved genuine zero-shot and few-shot calls. No third prompt variant or new provider call is claimed; the observed gain is small and includes regressions.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = summarize()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    faith = report["faithfulness"]
    print(f"Paired faithfulness: {faith['before_yes']}/{report['pair_count']} "
          f"to {faith['after_yes']}/{report['pair_count']} "
          f"({faith['fixed']} fixed, {faith['regressed']} regressed)")


if __name__ == "__main__":
    main()
