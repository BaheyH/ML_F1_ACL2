# Reproduce Member 1 evaluation

## Development results

Run from `milestone3/member1`:

```
python -m milestone3.member1.evaluate --mode rule --split development
python -m milestone3.member1.evaluate --mode embedding --split development
python -m milestone3.member1.evaluate --mode hybrid --split development
```

## Historical final evaluation (already used)

```
python -m milestone3.member1.evaluate --mode rule --split final --confirm-final
python -m milestone3.member1.evaluate --mode embedding --split final --confirm-final
python -m milestone3.member1.evaluate --mode hybrid --split final --confirm-final
```

The extra `--confirm-final` is only a deliberate-use guard, not security. This final set was previously evaluated; don't tune against it and call an improved score independent. The code writes `results/{mode}_{split}_metrics.json`, `*_predictions.csv`, and (with matplotlib) `*_confusion_matrix.png`.

## Required reporting

The assignment requires rule and neural accuracy plus confusion matrices for the same 12 labels. Treat `uncertain` as a nonmatching prediction. The chosen BGE model uses cosine similarity with threshold and margin. Include the misclassification examples and reasoning for deployment. The hybrid approach is optional and should be reported separately.

See `EVALUATION_RESULTS.md` for the frozen results and provenance. If you modify the classifier, create a **new** independently authored test set before evaluating and report both versions honestly.
