# Milestone 3 — Member 1 (intent classification + entity extraction)

**Integration-ready Member 1 module, not the complete MS3 chatbot.** Built for the team repository `ML_F1_ACL2/milestone3/member1/`. It does **not** run the Neo4j queries, LLM comparisons, Streamlit interface, or the MS1 podium model.

## Quick start (VS Code PowerShell)

Run these commands from the root of the cloned `ML_F1_ACL2` repository:

```powershell
python -m milestone3.member1.demo
python -m unittest discover -s milestone3/member1/tests -v
python -m milestone3.member1.evaluate --mode rule --split development
```

For the local neural model and hybrid routing:

```powershell
python -m pip install -r milestone3/member1/requirements-embeddings.txt
python -m milestone3.member1.evaluate --mode embedding --split development
python -m milestone3.member1.evaluate --mode hybrid --split development
```

Model: `BAAI/bge-small-en-v1.5`. The model downloads once from Hugging Face when first used. No paid API or Neo4j database connection is needed for Member 1.

## Deployable API

```python
from milestone3.member1.pipeline import Member1Pipeline

parser = Member1Pipeline(mode='hybrid')  # requires the embedding dependencies above
answer = parser.parse('Who won the 2019 German Grand Prix?')
# answer['status'] == 'ready'
# answer['intent'] == 'race_results'
# answer['metric'] == 'winner'
# answer['entities']['race_id'] == 1020
```

A follow-up is supported by passing session state from Member 4:

```python
previous = {
    'intent': answer['intent'],
    'metric': answer['metric'],
    'entities': answer['entities'],
}
answer2 = parser.parse('And in 2020?', previous=previous)
```

**Statuses:** `ready`, `clarify_intent`, `clarify_metric`, `clarify_entities`, `prediction_view`, and `out_of_scope`. Member 4 should show clarification prompts rather than silently guessing. `prediction_view` routes to Member 4's prediction form and Member 2's saved MS1 model; this module does not generate probabilities.

**Team contract:** See `TEAM_HANDOFF.md`, `INTENT_CONTRACT.csv`, and `TEAM_INTEGRATION.md`. All 12 intent labels and metric variants need team agreement. Member 2 must implement all claimed supported `(intent, metric)` query variants or the team must narrow the advertised coverage before submission.

## Provenance

Entity extraction reads names and aliases from the versioned
`milestone1/data/raw/` drivers, constructors, circuits, and races CSVs. It uses
only the ID sets from the versioned `milestone2/` CSVs to limit resolution to
entities in the unchanged graph. The raw files also contain 2025–2026 races
that the current graph cannot answer. No duplicate CSVs are stored in Member 1.

## Evaluation — READ THIS BEFORE REPORTING SCORES

The original 72 questions are **development data** and have been used for tuning. The 60-question `final` set has **already been evaluated by the user**. Do not call it unseen for future modifications.

User-reported frozen baseline (60 final questions): rule **24/60 = 40.0%**, embedding **36/60 = 60.0%**, hybrid **43/60 = 71.7%**. Development: 72/72 rule, 57/72 embedding, 71/72 hybrid (79.2% and 98.6% respectively). The rule final result was reproduced in this package; the neural results were supplied by the user and not independently rerun in this packaging environment.

Both required separate evaluations (rule/embedding) were performed; hybrid is an **additional** deployment comparison. The final questions must not be used to tune or retrofit the classifiers. Keep the final confusion-matrix outputs and predictions produced by the user's machine for the team report. See `EVALUATION_RESULTS.md` and `EVALUATION_GUIDE.md`.

## Verification + limitations

21 deterministic unit tests now pass. These test schema labels, graph-scoped CSV
row counts, entity disambiguation, follow-ups, output statuses, the later-race
boundary, and hybrid routing (with a fake neural test double). The real
embedding model was successfully run on the user's laptop, not in this
packaging environment. The 50-case offline Member 1-to-Member 2 route check
passes. App-level integration remains pending. No minimum accuracy threshold
exists in the MS3 PDF.

**Known limitations:** Free-text paraphrase robustness (the 60-question test shows errors), alias completeness, ambiguous names, historical venue changes, and some unresolved follow-ups. The graph may also lack an answer even for a recognized intent. The LLM must not fill missing graph results from its own knowledge.
