"""One-request manual check of the OpenRouter grounded-answer path."""

from __future__ import annotations

import argparse

from milestone3.src.grounded_answer import GroundingContext, answer_with_model
from milestone3.src.openrouter_client import OpenRouterClient


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model", default="openrouter/free",
        help="OpenRouter model ID; default is a free router for connection checks only",
    )
    args = parser.parse_args()

    context = GroundingContext(
        question="How many podiums did Sample Driver get?",
        intent="driver_season_podiums",
        entities={"driver": "Sample Driver", "year": 2022},
        rows=[{"driver": "Sample Driver", "season": 2022, "podiums": 2}],
        scope="Demonstration rows only; these are not real Formula 1 results.",
    )
    try:
        client = OpenRouterClient.from_env()
    except RuntimeError as error:
        parser.exit(1, f"Configuration error: {error}\n")

    result = answer_with_model(context, args.model, client)
    print(f"Model requested: {result.model_id}")
    print(f"Connection: {'FAILED' if result.error else 'OK'}")
    if result.error:
        print(f"Error: {result.error}")
    print(f"Answer: {result.answer}")
    print(f"Tokens: input={result.input_tokens}, output={result.output_tokens}")
    print(f"Latency: {result.latency_seconds:.2f} seconds")


if __name__ == "__main__":
    main()
