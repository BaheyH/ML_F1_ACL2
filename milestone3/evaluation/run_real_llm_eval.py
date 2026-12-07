"""Collect same-row, three-model LLM answers from live M2 graph facts.

The existing 50 QA items are checked against Neo4j first. The 47 graph cases
use rows returned by the correct registered template at run time; the
out-of-scope case has no rows. Clarification and prediction-view cases are
retained in retrieval QA but do not call an LLM here.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Iterable, Mapping, Sequence
from urllib.error import HTTPError

from milestone3.evaluation.evaluate_graph_retrieval import evaluate_cases, load_cases
from milestone3.evaluation.evaluate_llms import EvaluationCase, usage_summary
from milestone3.src.groq_client import GroqClient
from milestone3.src.grounded_answer import GroundingContext, answer_with_model
from milestone3.src.llm_models import DEFAULT_PROVIDER, MODEL_IDS_BY_PROVIDER, model_ids_for
from milestone3.src.neo4j_client import Neo4jReadOnlyClient
from milestone3.src.openrouter_client import OpenRouterClient
from milestone3.src.retrieval_trace import grounding_payload


DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "logs" / "real_llm_pilot.jsonl"
GROQ_OUTPUT = Path(__file__).resolve().parents[1] / "evaluation" / "results" / "groq_llm_records.jsonl"
LLM_STATUSES = {"success", "empty_result", "out_of_scope"}


class RateLimitReached(RuntimeError):
    """The provider rejected requests; stop instead of recording more fallbacks."""


class ProviderRequestRejected(RuntimeError):
    """Stop a batch on an HTTP error that needs diagnosis or later retry."""


class RateLimitAwareClient:
    """Retain nonsecret HTTP diagnostics hidden by the user-facing fallback."""

    def __init__(self, client: Any, *, provider: str = "provider") -> None:
        self.client = client
        self.provider = provider
        self.last_http_status: int | None = None
        self.last_limit_source: str | None = None

    def complete(self, model_id: str, prompt: str) -> Any:
        self.last_http_status = None
        self.last_limit_source = None
        try:
            return self.client.complete(model_id, prompt)
        except HTTPError as exc:
            self.last_http_status = exc.code
            try:
                payload = json.load(exc)
                self.last_limit_source = payload.get("error", {}).get("metadata", {}).get("limit_source")
            except (ValueError, OSError, AttributeError):
                pass
            raise


def build_real_cases(
    qa_cases: Iterable[Mapping[str, Any]], live_report: Mapping[str, Any],
) -> list[EvaluationCase]:
    """Freeze correct-template live rows so every model receives identical facts."""
    if live_report["routing"]["failed_ids"] or live_report["csv_fixture_failures"]:
        raise ValueError("Question routing or independent CSV checks failed")
    if live_report["live"] is None or live_report["live"]["failed_ids"]:
        raise ValueError("Live graph facts failed verification")

    live_by_id = {item["id"]: item for item in live_report["live_cases"]}
    contexts = []
    for case in qa_cases:
        if case["expected_status"] not in LLM_STATUSES:
            continue
        name = case["expected_template"]
        actual = live_by_id[case["id"]] if name else None
        result = {
            "intent": case["expected_intent"],
            "metric": case.get("expected_metric"),
            "template_name": name,
            "rows": actual["actual_rows"] if actual else [],
        }
        parsed = {"intent": case["expected_intent"], "entities": case["expected_entities"]}
        context = GroundingContext(**grounding_payload(case["question"], parsed, result))
        contexts.append(EvaluationCase(case["id"], context))
    return contexts


def _existing_records(path: Path, cases: Sequence[EvaluationCase]) -> dict[tuple[str, str, str], dict[str, Any]]:
    if not path.is_file():
        return {}
    contexts = {case.case_id: case.context for case in cases}
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        case_id = record["case_id"]
        if case_id in contexts:
            context = contexts[case_id]
            if record["retrieved_rows"] != [dict(row) for row in context.rows]:
                raise ValueError(f"Live facts changed for {case_id}; use a new output file")
            if record["scope"] != context.scope or record["question"] != context.question:
                raise ValueError(f"Question or scope changed for {case_id}; use a new output file")
        key = (case_id, record["model_id"], record["prompt_style"])
        if key in records:
            raise ValueError(f"Duplicate answer record for {key}")
        records[key] = record
    return records


def collect_real_records(
    cases: Sequence[EvaluationCase], model_ids: Sequence[str], styles: Sequence[str],
    client: Any, output: Path, *, retry_errors: bool = False,
    min_interval_seconds: float = 0.0,
) -> list[dict[str, Any]]:
    """Save each result and optionally replace failed calls on a later run."""
    if len(model_ids) < 3 or len(set(model_ids)) != len(model_ids):
        raise ValueError("Choose at least three distinct fixed model IDs")
    if len(styles) != 2 or set(styles) != {"zero_shot", "few_shot"}:
        raise ValueError("Compare both zero_shot and few_shot prompts")
    if min_interval_seconds < 0:
        raise ValueError("min_interval_seconds must be nonnegative")
    existing = _existing_records(output, cases)
    if any(item["model_id"] not in model_ids for item in existing.values()):
        raise ValueError("Output file has a different model lineup; use a separate file")
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    last_call_started: float | None = None
    for case in cases:
        for style in styles:
            for model_id in model_ids:
                key = (case.case_id, model_id, style)
                prior = existing.get(key)
                if prior and (not retry_errors or not prior["error"]):
                    records.append(prior)
                    continue
                if case.context.rows and case.context.intent != "out_of_scope":
                    if last_call_started is not None:
                        sleep(max(0.0, min_interval_seconds - (monotonic() - last_call_started)))
                    last_call_started = monotonic()
                answer = answer_with_model(case.context, model_id, client, style=style)
                if answer.used_fallback and getattr(client, "last_http_status", None) == 429:
                    source = getattr(client, "last_limit_source", None) or "unspecified"
                    raise RateLimitReached(
                        f"{getattr(client, 'provider', 'Provider')} HTTP 429 ({source}); "
                        "saved answers can be resumed later"
                    )
                if answer.used_fallback and getattr(client, "last_http_status", None) is not None:
                    raise ProviderRequestRejected(
                        f"{getattr(client, 'provider', 'Provider')} HTTP "
                        f"{client.last_http_status}; batch stopped for diagnosis"
                    )
                if answer.error:
                    raise ProviderRequestRejected(
                        f"{getattr(client, 'provider', 'Provider')} request failed; "
                        "batch stopped for diagnosis"
                    )
                record = {
                    "case_id": case.case_id,
                    "question": case.context.question,
                    "intent": case.context.intent,
                    "entities": dict(case.context.entities),
                    "retrieved_rows": [dict(row) for row in case.context.rows],
                    "scope": case.context.scope,
                    "prompt_style": style,
                    "attempts": (prior.get("attempts", 1) + 1) if prior else 1,
                    **asdict(answer),
                }
                if prior:
                    existing[key] = record
                    replacement = output.with_name(output.name + ".tmp")
                    replacement.write_text(
                        "".join(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n"
                                for item in existing.values()),
                        encoding="utf-8",
                    )
                    replacement.replace(output)
                else:
                    with output.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                    existing[key] = record
                records.append(record)
                print(f"{case.case_id} | {style} | {model_id} | "
                      f"{'fallback' if answer.used_fallback else 'answered'}", flush=True)
    return records


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--limit", type=int, default=1, help="LLM cases to run; default is a one-case pilot")
    cli.add_argument("--all", action="store_true", help="Use every eligible QA case")
    cli.add_argument("--provider", choices=tuple(MODEL_IDS_BY_PROVIDER), default=DEFAULT_PROVIDER)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--prepare-only", action="store_true", help="Verify live gold facts without LLM calls")
    cli.add_argument("--retry-errors", action="store_true", help="Retry saved API failures only")
    cli.add_argument("--min-interval-seconds", type=float,
                     help="Minimum gap between provider requests (default: 3.2/OpenRouter, 10/Groq)")
    args = cli.parse_args()
    if args.limit < 1:
        cli.error("--limit must be positive")

    qa_cases = load_cases()
    with Neo4jReadOnlyClient() as graph:
        report = evaluate_cases(qa_cases, live_client=graph)
    cases = build_real_cases(qa_cases, report)
    print(f"Live QA: {report['live']['passed']}/{report['live']['total']}; "
          f"routes: {report['routing']['passed']}/{report['routing']['total']}; "
          f"LLM-eligible cases: {len(cases)}")
    if args.prepare_only:
        return 0

    selected = cases if args.all else cases[:args.limit]
    output = args.output or (GROQ_OUTPUT if args.provider == "groq" else DEFAULT_OUTPUT)
    raw_client = (GroqClient.from_env(timeout_seconds=60) if args.provider == "groq"
                  else OpenRouterClient.from_env(timeout_seconds=60))
    interval = args.min_interval_seconds if args.min_interval_seconds is not None else (
        10.0 if args.provider == "groq" else 3.2
    )
    try:
        records = collect_real_records(
            selected, model_ids_for(args.provider), ("zero_shot", "few_shot"),
            RateLimitAwareClient(raw_client, provider=args.provider), output,
            retry_errors=args.retry_errors,
            min_interval_seconds=interval,
        )
    except (RateLimitReached, ProviderRequestRejected) as exc:
        print(exc)
        return 2
    print(f"Answer records: {len(records)}. Saved: {output}")
    print(json.dumps(usage_summary(records), indent=2, allow_nan=False))
    return int(any(record["error"] for record in records))


if __name__ == "__main__":
    raise SystemExit(main())
