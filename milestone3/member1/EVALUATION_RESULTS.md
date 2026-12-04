# Member 1 evaluation results and interpretation

## Freeze point

The classifiers used here are the versions present before the 60-question final run. The final set has already been inspected; it **cannot be used as an untouched test set for any future classifier tuning**. A later updated classifier should be assessed on a fresh, independently authored test set.

| Classifier | Development (72) | Final (60) |
|---|---:|---:|
| Rule-based | 72/72 (100.0%) | 24/60 (40.0%) |
| BGE embedding | 57/72 (79.2%) | 36/60 (60.0%) |
| Hybrid | 71/72 (98.6%) | 43/60 (71.7%) |

The numeric results above are from the user's terminal output. Rule-based final accuracy was independently reproduced when assembling this package. Neural/hybrid confusion matrices should be generated or copied from the user's `results/` folder; they are not fabricated here.

## Conclusion

Hybrid achieved the best score on this 60-question test (**71.7%**), but all three methods generalize worse than on the development set. Distinctive error groups include unusual paraphrases (e.g. novel ways to refer to pole position), ambiguous intent boundaries (historic podium counts vs predicted podium), and out-of-scope questions that lack explicit lexical cues. The rule classifier's 100% development score should **not** be presented as real-world accuracy.

## Deliverables for the report

- Accuracy and confusion matrix for rule and embedding on the **same** labeled set.
- Description of BGE model and similarity/cosine ranking, minimum score, and top-two margin (`threshold=0.42`, `margin=0.015` in the evaluation CLI).
- Why hybrid was selected for integration, and a clear separation between neural-only accuracy and hybrid accuracy.
- Mistake examples and classification abstentions (`uncertain`) counted as errors for accuracy.
- Labels, examples, and entity requirements in `INTENT_CONTRACT.csv`.
- Integration/output examples and tests of ambiguous/missing entity cases.

### Note on evaluation independence

The 72-question set was used during development to adjust thresholds and prototypes. The 60-question set was first run after freezing settings, then shown in the conversation. It is valid as the historical held-out evaluation of that frozen version, not as development data for improving its score.
