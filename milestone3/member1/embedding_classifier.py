"""Pretrained embedding-similarity classifier for the shared 12-label contract.

Independent of rule-based in-domain classification. Out-of-scope needs positive
explicit evidence; uncertainty always requests a rephrase.
"""
import re
import numpy as np
from .intent_specs import SPECS, LABELS
from .rule_classifier import OUT_PATTERNS

class EmbeddingClassifier:
    def __init__(self, model_name='BAAI/bge-small-en-v1.5', threshold=0.42,
                 margin=0.015):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                'Run from the repository root: python -m pip install -r '
                'milestone3/member1/requirements-embeddings.txt'
            ) from exc
        self.model = SentenceTransformer(model_name)
        self.threshold = float(threshold)
        self.margin = float(margin)
        self.examples = [(spec.name, phrase) for spec in SPECS
                         if spec.name != 'out_of_scope' for phrase in spec.examples]
        self.vectors = np.asarray(self.model.encode(
            [phrase for _, phrase in self.examples],
            normalize_embeddings=True, show_progress_bar=False))
        self.intent_indices = {
            label: np.array([i for i, (name, _) in enumerate(self.examples) if name == label])
            for label in LABELS if label != 'out_of_scope'
        }

    def classify(self, text, previous_intent=None):
        question = text.strip()
        q = question.lower()
        # Explicit unsupported topic only. No low-score -> out_of_scope shortcut.
        if any(re.search(pattern, q) for pattern in OUT_PATTERNS):
            return {'intent': 'out_of_scope', 'confidence': 1.0,
                    'reason': 'explicit unsupported domain'}
        # For *unambiguous* elliptical followups, preserve the previous intent.
        # Member 4 remains responsible for the entity cache and context.
        if previous_intent in LABELS and previous_intent != 'out_of_scope':
            if re.fullmatch(r'(?:and |what about |how about |in |for )?(?:19|20)\d{2}\??',q):
                return {'intent': previous_intent, 'confidence': 1.0,
                        'reason': 'elliptical follow-up'}
        query = np.asarray(self.model.encode([question], normalize_embeddings=True,
                                             show_progress_bar=False))[0]
        sims = self.vectors @ query
        ranking = []
        for label, idx in self.intent_indices.items():
            values = np.sort(sims[idx])[-3:]
            # Multiple representative examples reduce sensitivity to a single phrasing.
            score = 0.75 * float(values[-1]) + 0.25 * float(values.mean())
            ranking.append((label, score))
        ranking.sort(key=lambda pair: pair[1], reverse=True)
        label, score = ranking[0]
        gap = score - ranking[1][1]
        common = {'confidence': round(score, 4), 'margin': round(gap, 4),
                  'candidates': [(name, round(value, 4)) for name, value in ranking[:3]]}
        if score < self.threshold or gap < self.margin:
            return {'intent': None, 'reason': 'uncertain; request rephrase', **common}
        return {'intent': label, 'reason': 'semantic similarity', **common}
