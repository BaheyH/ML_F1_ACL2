"""Rerun a frozen challenge set with one grounding-focused TASK revision.

The baseline records supply the exact question, entities, rows, scope, model
IDs, and zero/few-shot prompts. Only the added TASK instruction changes.
Successful responses are appended as they arrive, so a rate-limited run can
resume without losing paid calls. This script never writes credentials.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

from milestone3.evaluation.score_llm_eval import GROQ_RECORDS, load_records
from milestone3.src.groq_client import GroqClient
from milestone3.src.llm_models import GROQ_MODEL_IDS


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "evaluation" / "results" / "groq_prompt_improvement_records.jsonl"
CHALLENGE_CASES = (
    "head_to_head_race_finishes", "race_classification", "circuit_race_count",
    "grid_largest_loss", "h2h_qualifying_mclaren", "q3_known_zero",
    "h2h_different_teams",
)
TASK_REVISION = (
    "\n\nBefore replying, check each name, number, status, and comparison against "
    "the retrieved rows. For list questions include every retrieved row in "
    "the same order; a row with a non-finished status is not a finisher. "
    "A shared-race comparison does not establish that both drivers finished. "
    "Describe a negative grid change as a loss, without saying someone lost "
    "a negative number of places. A zero count does not establish that other "
    "data is unavailable. Begin directly with the answer; do not add a speaker "
    "label, invented name, or unrelated aside. Keep the scope sentence brief."
)


def baseline_subset() -> list[dict]:
    records = [record for record in load_records(GROQ_RECORDS)
               if record["case_id"] in CHALLENGE_CASES and record.get("prompt")
               and not record.get("error")]
    expected = {(case, model, style) for case in CHALLENGE_CASES
                for model in GROQ_MODEL_IDS for style in ("zero_shot", "few_shot")}
    seen = {(item["case_id"], item["model_id"], item["prompt_style"])
            for item in records}
    if len(records) != len(expected) or seen != expected:
        raise ValueError("Challenge set is incomplete in the frozen baseline")
    by_context = {}
    for item in records:
        key = item["case_id"], item["prompt_style"]
        context = (item["question"], item["entities"], item["retrieved_rows"],
                   item["scope"], item["prompt"])
        if key in by_context and by_context[key] != context:
            raise ValueError(f"Models saw different inputs for {key}")
        by_context[key] = context
    return records


def run(output: Path = OUTPUT, *, min_interval_seconds: float = 2.1) -> None:
    if min_interval_seconds < 0:
        raise ValueError("Minimum interval must be nonnegative")
    baseline = baseline_subset()
    existing = {tuple(item[key] for key in ("case_id", "model_id", "prompt_style")): item
                for item in load_records(output)} if output.is_file() else {}
    if any(item["prompt"] != base["prompt"] + TASK_REVISION or
           item["retrieved_rows"] != base["retrieved_rows"] or
           item["question"] != base["question"] or item["entities"] != base["entities"]
           for base in baseline
           if (item := existing.get((base["case_id"], base["model_id"],
                                    base["prompt_style"]))) is not None):
        raise ValueError("Existing improvement records have different inputs")
    client = GroqClient.from_env(timeout_seconds=60)
    output.parent.mkdir(parents=True, exist_ok=True)
    last_call = None
    for base in baseline:
        key = base["case_id"], base["model_id"], base["prompt_style"]
        if key in existing:
            continue
        if last_call is not None:
            time.sleep(max(0.0, min_interval_seconds - (time.monotonic() - last_call)))
        last_call = time.monotonic()
        prompt = base["prompt"] + TASK_REVISION
        start = time.monotonic()
        try:
            response = client.complete(base["model_id"], prompt)
        except HTTPError as exc:
            raise RuntimeError(f"Provider HTTP {exc.code}; saved results can be resumed") from None
        except URLError:
            raise RuntimeError("Provider network unavailable; saved results can be resumed") from None
        record = {field: base[field] for field in
                  ("case_id", "question", "intent", "entities", "retrieved_rows",
                   "scope", "prompt_style", "model_id")}
        record.update(answer=response.text, prompt=prompt,
                      latency_seconds=time.monotonic() - start,
                      input_tokens=response.input_tokens,
                      output_tokens=response.output_tokens,
                      error=None, used_fallback=False)
        with output.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        existing[key] = record
        print(f"Saved {len(existing)}/{len(baseline)}: {base['case_id']} "
              f"{base['model_id']} {base['prompt_style']}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--min-interval", type=float, default=2.1)
    args = parser.parse_args()
    run(args.output, min_interval_seconds=args.min_interval)


if __name__ == "__main__":
    main()
