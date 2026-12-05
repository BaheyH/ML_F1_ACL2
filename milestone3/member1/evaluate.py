"""Evaluate the two approaches on identical question sets.

The old 72-question set is DEVELOPMENT DATA (it has already been used for tuning).
The new final set must only be run once after fixing the model/thresholds.
"""
import argparse
import csv
import json
from pathlib import Path
from milestone3.member1.intent_specs import LABELS
from milestone3.member1.rule_classifier import classify as rule_classify

ROOT = Path(__file__).resolve().parent
SPLITS = {'development': ROOT / 'tests' / 'intent_test_set.csv',
          'final': ROOT / 'tests' / 'intent_final_test_set.csv'}


def evaluate(mode='rule', threshold=0.42, margin=0.015,
             split='development', show_scores=False):
    if split not in SPLITS:
        raise ValueError('split must be development or final')
    if mode == 'embedding':
        from .embedding_classifier import EmbeddingClassifier
        classifier = EmbeddingClassifier(threshold=threshold, margin=margin).classify
    elif mode == 'rule':
        classifier = rule_classify
    elif mode == 'hybrid':
        from .embedding_classifier import EmbeddingClassifier
        from .pipeline import hybrid_classify
        model = EmbeddingClassifier(threshold=threshold, margin=margin)
        classifier = lambda question: hybrid_classify(question, neural=model)
    else:
        raise ValueError('mode must be rule, embedding, or hybrid')
    with SPLITS[split].open(encoding='utf-8', newline='') as handle:
        questions = list(csv.DictReader(handle))
    gold = [row['gold_intent'] for row in questions]
    if not all(label in LABELS for label in gold):
        raise ValueError('Test file has a label that is not in intent_specs.LABELS')
    responses = [classifier(row['question']) for row in questions]
    predicted = [res.get('intent') or 'uncertain' for res in responses]
    labels = list(LABELS) + ['uncertain']
    matrix = [[sum(g == a and p == b for g, p in zip(gold, predicted))
               for b in labels] for a in labels]
    correct = sum(g == p for g, p in zip(gold, predicted))
    stats = {'mode': mode, 'split': split, 'accuracy': correct / len(gold),
             'correct': correct, 'total': len(gold), 'labels': labels,
             'confusion_matrix': matrix,
             'threshold': threshold if mode == 'embedding' else None,
             'margin': margin if mode == 'embedding' else None}
    output = ROOT / 'results'
    output.mkdir(exist_ok=True)
    prefix = f'{mode}_{split}'
    (output / f'{prefix}_metrics.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')
    with (output / f'{prefix}_predictions.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['question', 'gold_intent', 'predicted_intent', 'correct',
                         'confidence', 'margin', 'alternatives'])
        for row, g, p, res in zip(questions, gold, predicted, responses):
            writer.writerow([row['question'], g, p, int(g == p),
                             res.get('confidence'), res.get('margin'),
                             json.dumps(res.get('candidates', res.get('alternatives', [])))])
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(12, 11))
        ax.imshow(matrix, cmap='Blues', interpolation='nearest')
        ax.set_xticks(range(len(labels)), labels, rotation=90, fontsize=8)
        ax.set_yticks(range(len(labels)), labels, fontsize=8)
        ax.set_xlabel('Predicted intent')
        ax.set_ylabel('True intent')
        ax.set_title(f'{mode.title()} — {split} set (accuracy {stats["accuracy"]:.1%})')
        fig.tight_layout()
        fig.savefig(output / f'{prefix}_confusion_matrix.png', dpi=150)
        plt.close(fig)
    except ImportError:
        print('Matplotlib missing: PNG matrix not generated (JSON matrix is saved).')
    print(f'{mode.upper()} [{split}]: {correct}/{len(gold)} = {stats["accuracy"]:.1%}')
    print('Incorrect or uncertain:')
    for row, g, p, res in zip(questions, gold, predicted, responses):
        if g != p:
            print(' -', g, '->', p, ':', row['question'])
            if show_scores:
                print('   ', res.get('candidates', []))
    print(f'Results written to {output}/ with prefix {prefix}')
    return stats


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['rule', 'embedding', 'hybrid'], default='rule')
    parser.add_argument('--split', choices=list(SPLITS), default='development')
    parser.add_argument('--threshold', type=float, default=0.42)
    parser.add_argument('--margin', type=float, default=0.015)
    parser.add_argument('--show-scores', action='store_true')
    parser.add_argument('--confirm-final', action='store_true',
                        help='Final set is single-use: run only after freezing all settings')
    args = parser.parse_args()
    if args.split == 'final' and not args.confirm_final:
        parser.error('Final set is held out. Freeze settings first, then pass --confirm-final.')
    evaluate(args.mode, args.threshold, args.margin, args.split, args.show_scores)
