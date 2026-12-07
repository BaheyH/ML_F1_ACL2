"""Compare three fixed models on one clearly labelled demonstration case."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from milestone3.evaluation.evaluate_llms import EvaluationCase, collect_answer_records
from milestone3.src.grounded_answer import GroundingContext
from milestone3.src.llm_models import OPENROUTER_MODEL_IDS
from milestone3.src.openrouter_client import OpenRouterClient


OUTPUT = Path(__file__).resolve().parents[1] / "logs" / "demo_llm_comparison.jsonl"


def main() -> None:
    # A model may return characters unsupported by Windows' active code page.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    context = GroundingContext(
        question="Which driver had the most podiums in these 2022 rows?",
        intent="season_podium_leader",
        entities={"year": 2022},
        rows=[
            {"driver": "Sample A", "season": 2022, "podiums": 4},
            {"driver": "Sample B", "season": 2022, "podiums": 2},
            {"driver": "Sample C", "season": 2022, "podiums": 3},
        ],
        scope="Demonstration rows only; not real Formula 1 results. Sprint races excluded.",
    )
    records = collect_answer_records(
        [EvaluationCase("demo-season-podium-leader", context)],
        OPENROUTER_MODEL_IDS,
        OpenRouterClient.from_env(timeout_seconds=60),
        styles=("zero_shot",),
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    print("Demonstration comparison only; not a Milestone 3 evaluation score.")
    for record in records:
        print(f"\nModel: {record['model_id']}")
        print(f"Status: {'API connection error' if record['error'] else 'OK'}")
        print(f"Answer: {record['answer']}")
        print(f"Latency: {record['latency_seconds']:.2f}s; tokens: "
              f"{record['input_tokens']} in / {record['output_tokens']} out")
    print(f"\nDetailed records: {OUTPUT}")


if __name__ == "__main__":
    main()
