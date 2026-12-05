"""Member 1 integration API. Member 4 owns long-lived session storage.

Modes:
  rule: independent keyword/pattern classifier
  embedding: independent BGE similarity classifier
  hybrid: rules for *unambiguous* patterns, embeddings for unresolved questions

Keep rule and embedding separate in the required evaluation; hybrid is an
optional deployment mode and must not be reported as embedding-only accuracy.
"""
from .intent_specs import BY_NAME
from .rule_classifier import classify as classify_rule, detect_metric
from .entities import F1Entities


def hybrid_classify(message, previous_intent=None, neural=None):
    """Choose confidently resolved rules, otherwise use the neural classifier.

    Unsupported topics must have positive rule evidence. An ambiguous rule or
    uncertain neural classification prompts clarification rather than guessing.
    """
    rule = classify_rule(message, previous_intent)
    if rule.get('intent') == 'out_of_scope':
        return {**rule, 'method': 'hybrid:explicit_out_of_scope'}
    if rule.get('confidence') == 'cached':
        return {**rule, 'method': 'hybrid:cached_followup'}

    # Explicit, domain-specific cues take priority over semantic ambiguity.
    explicit = {'prediction cue', 'comparison cue', 'grid change cue',
                'constructor and statistic cues', 'season participation/leader cue'}
    if rule.get('intent') and rule.get('reason') in explicit:
        return {**rule, 'method': 'hybrid:explicit_rule'}

    # A single non-overlapping rule + an identified subtype is strong evidence.
    # Other cases go to embeddings instead of relying on pattern ordering.
    if (rule.get('intent') and rule.get('reason') == 'matching pattern'
            and not rule.get('alternatives')
            and detect_metric(rule['intent'], message)):
        return {**rule, 'method': 'hybrid:single_rule'}

    if neural is None:
        # For dependency-light tests; real hybrid mode constructs a neural model.
        return {'intent': None, 'confidence': 'uncertain',
                'reason': 'neural classifier unavailable; request rephrase',
                'method': 'hybrid:clarify'}
    prediction = neural.classify(message, previous_intent)
    return {**prediction, 'method': 'hybrid:embedding'}


class Member1Pipeline:
    def __init__(self, mode='rule', threshold=0.42, margin=0.015):
        self.resolver = F1Entities()
        if mode not in ('rule', 'embedding', 'hybrid'):
            raise ValueError('mode must be rule, embedding or hybrid')
        self.mode = mode
        self.neural = None
        if mode in ('embedding', 'hybrid'):
            from .embedding_classifier import EmbeddingClassifier
            self.neural = EmbeddingClassifier(threshold=threshold, margin=margin)

    def parse(self, message, previous=None):
        """previous={'intent':..., 'entities':..., 'metric':...} from Member 4.
        Returns a serializable dict; does not execute Cypher.
        """
        previous = previous or {}
        last_intent = previous.get('intent')
        if self.mode == 'hybrid':
            cls = hybrid_classify(message, last_intent, self.neural)
        elif self.neural:
            cls = self.neural.classify(message, last_intent)
        else:
            cls = classify_rule(message, last_intent)
        intent = cls.get('intent')
        if not intent:
            return {'status': 'clarify_intent', 'intent': None, 'classification': cls,
                    'prompt': 'Could you rephrase your Formula 1 question?',
                    'entities': previous.get('entities', {})}
        if intent == 'out_of_scope':
            return {'status': 'out_of_scope', 'intent': intent, 'classification': cls,
                    'prompt': 'I do not have data to answer that question.',
                    'entities': previous.get('entities', {})}
        metric = detect_metric(intent, message)
        if not metric and intent == last_intent:
            metric = previous.get('metric')
        result = self.resolver.extract(
            message, intent, metric,
            previous.get('entities', {}) if last_intent == intent else {})
        if intent == 'podium_prediction':
            return {'status': 'prediction_view', 'intent': intent, 'metric': 'predict',
                    'classification': cls, **result}
        if not metric:
            return {'status': 'clarify_metric', 'intent': intent, 'metric': None,
                    'classification': cls, **result,
                    'prompt': 'Which statistic would you like (e.g., wins, podiums, points)?'}
        if result['needs_clarification']:
            missing = result['missing']
            ambiguous = result['ambiguous']
            prompt = 'Please clarify ' + (
                ', '.join(a['name'] for a in ambiguous) if ambiguous
                else ', '.join(missing)) + '.'
            return {'status': 'clarify_entities', 'intent': intent, 'metric': metric,
                    'classification': cls, **result, 'prompt': prompt}
        return {'status': 'ready', 'intent': intent, 'metric': metric,
                'classification': cls, **result}
