"""Mocked checks for freezing live rows and resuming LLM comparisons."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock
from urllib.error import HTTPError, URLError

from milestone3.evaluation.evaluate_graph_retrieval import load_cases
from milestone3.evaluation.run_real_llm_eval import (
    ProviderRequestRejected, RateLimitAwareClient, RateLimitReached,
    build_real_cases, collect_real_records,
)
from milestone3.src.grounded_answer import ModelResponse


class RealLlmEvalTests(TestCase):
    def test_network_error_stops_before_batch_records_fallback(self) -> None:
        sample = load_cases()[0]
        report = {
            "routing": {"failed_ids": []}, "csv_fixture_failures": [],
            "live": {"failed_ids": []},
            "live_cases": [{"id": sample["id"], "actual_rows": sample["gold_facts"]}],
        }
        cases = build_real_cases((sample,), report)
        provider = MagicMock()
        provider.complete.side_effect = URLError("network unavailable")
        with TemporaryDirectory() as folder:
            output = Path(folder) / "answers.jsonl"
            with self.assertRaises(ProviderRequestRejected):
                collect_real_records(cases, ("a", "b", "c"),
                                     ("zero_shot", "few_shot"),
                                     RateLimitAwareClient(provider, provider="groq"), output)
            self.assertFalse(output.exists())
        self.assertEqual(provider.complete.call_count, 1)

    def test_http_access_error_stops_before_batch_records_fallback(self) -> None:
        sample = load_cases()[0]
        report = {
            "routing": {"failed_ids": []}, "csv_fixture_failures": [],
            "live": {"failed_ids": []},
            "live_cases": [{"id": sample["id"], "actual_rows": sample["gold_facts"]}],
        }
        cases = build_real_cases((sample,), report)
        provider = MagicMock()
        provider.complete.side_effect = HTTPError(
            "https://api.groq.com", 403, "blocked", {}, BytesIO(b"error code: 1010"),
        )
        with TemporaryDirectory() as folder:
            output = Path(folder) / "answers.jsonl"
            with self.assertRaises(ProviderRequestRejected):
                collect_real_records(cases, ("a", "b", "c"),
                                     ("zero_shot", "few_shot"),
                                     RateLimitAwareClient(provider, provider="groq"), output)
            self.assertFalse(output.exists())
        self.assertEqual(provider.complete.call_count, 1)

    def test_daily_limit_stops_without_saving_fake_answer(self) -> None:
        sample = load_cases()[0]
        report = {
            "routing": {"failed_ids": []}, "csv_fixture_failures": [],
            "live": {"failed_ids": []},
            "live_cases": [{"id": sample["id"], "actual_rows": sample["gold_facts"]}],
        }
        cases = build_real_cases((sample,), report)
        payload = b'{"error":{"metadata":{"limit_source":"openrouter_free_tier_daily"}}}'
        error = HTTPError("https://openrouter.ai", 429, "rate limited", {}, BytesIO(payload))
        provider = MagicMock()
        provider.complete.side_effect = error
        with TemporaryDirectory() as folder:
            output = Path(folder) / "answers.jsonl"
            with self.assertRaises(RateLimitReached):
                collect_real_records(cases, ("a", "b", "c"),
                                     ("zero_shot", "few_shot"),
                                     RateLimitAwareClient(provider), output)
            self.assertFalse(output.exists())
        self.assertEqual(provider.complete.call_count, 1)

    def test_context_uses_live_template_rows_and_refuses_out_of_scope(self) -> None:
        sample = load_cases()[0]
        refusal = next(case for case in load_cases() if case["expected_status"] == "out_of_scope")
        live_row = dict(sample["gold_facts"][0], total_points=123.5)
        report = {
            "routing": {"failed_ids": []}, "csv_fixture_failures": [],
            "live": {"failed_ids": []},
            "live_cases": [{"id": sample["id"], "actual_rows": [live_row]}],
        }
        cases = build_real_cases((sample, refusal), report)
        self.assertEqual(cases[0].context.rows, [live_row])
        self.assertIn("approved", cases[0].context.scope)
        self.assertEqual(cases[1].context.intent, "out_of_scope")
        self.assertEqual(cases[1].context.rows, [])

    def test_six_records_share_frozen_rows_and_resume_without_extra_calls(self) -> None:
        sample = load_cases()[0]
        report = {
            "routing": {"failed_ids": []}, "csv_fixture_failures": [],
            "live": {"failed_ids": []},
            "live_cases": [{"id": sample["id"], "actual_rows": sample["gold_facts"]}],
        }
        cases = build_real_cases((sample,), report)
        client = MagicMock()
        client.complete.return_value = ModelResponse("Answer grounded in the row.", 20, 7)
        models = ("fixed-a", "fixed-b", "fixed-c")
        styles = ("zero_shot", "few_shot")
        with TemporaryDirectory() as folder:
            output = Path(folder) / "answers.jsonl"
            first = collect_real_records(cases, models, styles, client, output)
            second = collect_real_records(cases, models, styles, client, output)
            saved = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            saved[1]["error"] = "API connection error"
            saved[1]["used_fallback"] = True
            output.write_text("".join(json.dumps(item) + "\n" for item in saved), encoding="utf-8")
            retried = collect_real_records(cases, models, styles, client, output, retry_errors=True)
            after_retry = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((len(first), len(second), len(saved)), (6, 6, 6))
        self.assertEqual(client.complete.call_count, 7)
        self.assertEqual(len(after_retry), 6)
        self.assertEqual(len(retried), 6)
        self.assertFalse(any(item["error"] for item in after_retry))
        self.assertEqual(after_retry[1]["attempts"], 2)
        self.assertEqual({tuple(sorted(record["retrieved_rows"][0].items())) for record in saved},
                         {tuple(sorted(sample["gold_facts"][0].items()))})

