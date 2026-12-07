"""Groq adapter and separate credential checks without live API calls."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from milestone3.src.groq_client import ENDPOINT, GroqClient
from milestone3.src.llm_models import GROQ_MODEL_IDS, OPENROUTER_MODEL_IDS, model_ids_for
from milestone3.src.settings import get_groq_api_key


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class GroqClientTests(TestCase):
    def test_request_and_usage_mapping(self) -> None:
        payload = {
            "choices": [{"message": {"content": "  grounded result  "}}],
            "usage": {"prompt_tokens": 31, "completion_tokens": 9},
        }
        captured = {}

        def fake_urlopen(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse(json.dumps(payload).encode("utf-8"))

        with patch("milestone3.src.groq_client.urlopen", fake_urlopen):
            client = GroqClient("test-secret", timeout_seconds=12)
            response = client.complete(GROQ_MODEL_IDS[0], "Answer from these rows")
        request = captured["request"]
        self.assertEqual(request.full_url, ENDPOINT)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(request.get_header("User-agent"), "ML-F1-ACL2/1.0")
        self.assertEqual(request.get_header("Accept"), "application/json")
        self.assertEqual(captured["timeout"], 12)
        self.assertEqual(json.loads(request.data)["model"], GROQ_MODEL_IDS[0])
        self.assertEqual((response.text, response.input_tokens, response.output_tokens),
                         ("grounded result", 31, 9))
        self.assertNotIn("test-secret", repr(client))

    def test_groq_key_is_separate_from_openrouter(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, ".env").write_text(
                "LLM_API_KEY=openrouter-secret\nGROQ_API_KEY=groq-secret\n", encoding="utf-8",
            )
            with patch("milestone3.src.settings.PROJECT_ROOT", Path(folder)):
                with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
                    self.assertEqual(get_groq_api_key(), "groq-secret")
                with patch.dict(os.environ, {"GROQ_API_KEY": "process-groq"}):
                    self.assertEqual(get_groq_api_key(), "process-groq")
        self.assertNotEqual(GROQ_MODEL_IDS, OPENROUTER_MODEL_IDS)
        self.assertEqual(model_ids_for("groq"), GROQ_MODEL_IDS)
        with self.assertRaises(ValueError):
            model_ids_for("other")

