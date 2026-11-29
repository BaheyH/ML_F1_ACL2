"""Provider adapter tests with no network or paid API dependency."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from milestone3.src.openrouter_client import ENDPOINT, OpenRouterClient
from milestone3.src.settings import get_llm_api_key


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class OpenRouterClientTests(unittest.TestCase):
    def test_request_and_response_mapping(self):
        payload = {
            "choices": [{"message": {"content": "  grounded answer  "}}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 8},
        }
        captured = {}

        def fake_urlopen(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse(json.dumps(payload).encode("utf-8"))

        with patch("milestone3.src.openrouter_client.urlopen", fake_urlopen):
            client = OpenRouterClient("test-secret", timeout_seconds=7)
            result = client.complete("provider/model", "Use these rows")

        request = captured["request"]
        self.assertEqual(request.full_url, ENDPOINT)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(captured["timeout"], 7)
        self.assertEqual(json.loads(request.data), {
            "model": "provider/model",
            "messages": [{"role": "user", "content": "Use these rows"}],
        })
        self.assertEqual((result.text, result.input_tokens, result.output_tokens),
                         ("grounded answer", 42, 8))
        self.assertNotIn("test-secret", repr(client))

    def test_invalid_or_empty_responses_raise_for_fallback_layer(self):
        client = OpenRouterClient("test-secret")
        with self.assertRaises(ValueError):
            client.complete("", "prompt")
        for payload in ({"choices": [{"message": {"content": ""}}]},
                        {"choices": [{"message": {"content": None}}]}):
            with patch("milestone3.src.openrouter_client.urlopen",
                       return_value=FakeResponse(json.dumps(payload).encode())):
                with self.assertRaises(ValueError):
                    client.complete("provider/model", "prompt")

    def test_settings_prefers_process_env_and_reads_ignored_file(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".env").write_text("LLM_API_KEY=local-secret\n", encoding="utf-8")
            with patch("milestone3.src.settings.PROJECT_ROOT", Path(directory)):
                with patch.dict(os.environ, {"OPENROUTER_API_KEY": "", "LLM_API_KEY": ""}):
                    self.assertEqual(get_llm_api_key(), "local-secret")
                with patch.dict(os.environ, {"OPENROUTER_API_KEY": "process-secret"}):
                    self.assertEqual(get_llm_api_key(), "process-secret")


if __name__ == "__main__":
    unittest.main()
