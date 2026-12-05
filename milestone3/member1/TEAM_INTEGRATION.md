# Team integration instructions

The **same 12 intent labels** must be used by all four members. Start with `INTENT_CONTRACT.csv` and `intent_specs.py`, not ad-hoc string names.

## Member 2 — Retrieval and prediction

- Route by **both** `result['intent']` and `result['metric']`. These are broader intent families, and each metric can need a different parameterized Cypher template.
- Pass `result['entities']` identifiers as query parameters (`driver_id`, `constructor_id`, `circuit_id`, `race_id`, `year`, `start_year`, `end_year`). No string concatenation of user content into Cypher.
- Return 'no graph data' if the query has no rows. Don't supply missing facts from an LLM.
- Confirm ten graph question types, seven PDF categories, >=3 multi-hop templates, >=2 with >1 entity, >=6 genuinely new families compared with MS2's five verification queries. The intent table alone is **not** evidence that the queries exist.
- Saved MS1 model+preprocessing and live SHAP/LIME are outside Member 1.

## Member 3 — LLM

- Ground answers in retrieved rows only; use intent+metric and normalized entities for context.
- Compare 3 answer models independently, zero-shot/few-shot, and log performance as specified by the PDF.

## Member 4 — UI and session

- Instantiate `Member1Pipeline(mode='hybrid')` after installing embedding dependencies, or `mode='rule'` for a dependency-light fallback.
- Store `{intent, metric, entities}` in Streamlit session state after a resolved in-scope turn.
- Pass prior state back into `parse(message, previous=state)`; do not clear it after out-of-scope.
- Implement `clarify_intent`, `clarify_metric`, `clarify_entities`, `prediction_view` as different UI branches. Display current entities/cache in UI.
- Do not treat a `ready` parse as a true answer. It is only a safe handoff for retrieval.

## Sample parse result

```
{
  "status": "ready", "intent": "race_results", "metric": "winner",
  "entities": {"year": 2019, "race_id": 1020, "circuit_id": 10},
  "missing": [], "ambiguous": [], "needs_clarification": false
}
```

A `clarify_entities` result may supply `ambiguous` options with IDs. When the user resolves an ambiguous driver or constructor, Member 4 should map that choice back into the cached state; integration of that clarification flow is not yet live-tested.

**No credentials:** Keep Neo4j `config.txt`, API keys and `.env` out of commits. `git add milestone3/member1` stages only the new module.
