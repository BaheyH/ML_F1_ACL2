"""Package-level evaluation imports must work from the repository root."""

import unittest
from unittest.mock import patch

from milestone3.member1.evaluate import evaluate


class ReachedClassifierConstruction(Exception):
    """Stop before loading model weights or writing evaluation files."""


class EvaluationImportTests(unittest.TestCase):
    def test_embedding_and_hybrid_resolve_package_imports(self):
        for mode in ("embedding", "hybrid"):
            with self.subTest(mode=mode):
                with patch(
                    "milestone3.member1.embedding_classifier.EmbeddingClassifier",
                    side_effect=ReachedClassifierConstruction,
                ):
                    with self.assertRaises(ReachedClassifierConstruction):
                        evaluate(mode=mode, split="development")


if __name__ == "__main__":
    unittest.main()
