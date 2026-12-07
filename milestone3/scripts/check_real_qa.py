"""Run one real graph question through retrieval and a selected LLM.

This is a terminal smoke check, not the scored three-model evaluation.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.groq_client import GroqClient
from milestone3.src.grounded_answer import AnswerClient, GroundingContext, answer_with_model
from milestone3.src.llm_models import DEFAULT_PROVIDER, MODEL_IDS_BY_PROVIDER, model_ids_for
from milestone3.src.neo4j_client import Neo4jClientError, Neo4jReadOnlyClient
from milestone3.src.openrouter_client import OpenRouterClient
from milestone3.src.retrieval_engine import RetrievalEngine
from milestone3.src.retrieval_trace import grounding_payload


DEFAULT_QUESTION = "How many podiums did Lewis Hamilton get in 2021?"
ANSWERABLE = {"success", "empty_result", "out_of_scope"}


def run_question(
    question: str,
    model_id: str,
    style: str,
    *,
    parser: Member1Pipeline,
    graph: Neo4jReadOnlyClient,
    answer_client: AnswerClient,
) -> dict[str, Any]:
    """Keep user text in parsing and prompts, never in Cypher construction."""
    parsed = parser.parse(question)
    retrieved = RetrievalEngine(graph).retrieve(parsed)
    response: dict[str, Any] = {
        "status": retrieved["status"],
        "intent": parsed.get("intent"),
        "metric": parsed.get("metric"),
        "entities": parsed.get("entities") or {},
        "template_name": retrieved.get("template_name"),
        "parameters": retrieved.get("parameters") or {},
        "rows": retrieved.get("rows") or [],
        "message": retrieved.get("message") or parsed.get("prompt"),
    }
    if retrieved["status"] not in ANSWERABLE:
        return response

    context = GroundingContext(**grounding_payload(question, parsed, retrieved))
    answer = answer_with_model(context, model_id, answer_client, style=style)
    response.update(
        model_id=answer.model_id,
        answer=answer.answer,
        error=answer.error,
        used_fallback=answer.used_fallback,
        input_tokens=answer.input_tokens,
        output_tokens=answer.output_tokens,
        latency_seconds=answer.latency_seconds,
    )
    return response


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--question", default=DEFAULT_QUESTION)
    cli.add_argument("--provider", choices=tuple(MODEL_IDS_BY_PROVIDER), default=DEFAULT_PROVIDER)
    cli.add_argument("--model")
    cli.add_argument("--style", choices=("zero_shot", "few_shot"), default="zero_shot")
    args = cli.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

    try:
        parser = Member1Pipeline(mode="rule")
        model_id = args.model or model_ids_for(args.provider)[0]
        if model_id not in model_ids_for(args.provider):
            cli.error("--model must be one of the fixed model IDs for --provider")
        answer_client = (GroqClient.from_env(timeout_seconds=60) if args.provider == "groq"
                         else OpenRouterClient.from_env(timeout_seconds=60))
        with Neo4jReadOnlyClient() as graph:
            result = run_question(
                args.question, model_id, args.style,
                parser=parser, graph=graph, answer_client=answer_client,
            )
    except (Neo4jClientError, RuntimeError) as error:
        print(f"Connection or setup error: {error}", file=sys.stderr)
        return 1

    print(f"Question: {args.question}")
    print(f"Intent / metric: {result['intent']} / {result['metric']}")
    print(f"Entities: {json.dumps(result['entities'], ensure_ascii=False)}")
    print(f"Retrieval: {result['status']} ({result['template_name']})")
    if result["template_name"]:
        print(f"Parameters: {json.dumps(result['parameters'], ensure_ascii=False)}")
        print(f"Real Neo4j rows: {json.dumps(result['rows'], ensure_ascii=False)}")
    if "answer" not in result:
        print(f"Next step: {result['message']}")
        return 2
    print(f"Model: {result['model_id']}")
    if result["error"]:
        print(f"Error: {result['error']}")
    print(f"Answer: {result['answer']}")
    print(f"Tokens: input={result['input_tokens']}, output={result['output_tokens']}")
    print(f"Latency: {result['latency_seconds']:.2f} seconds")
    return int(bool(result["error"]))


if __name__ == "__main__":
    raise SystemExit(main())
