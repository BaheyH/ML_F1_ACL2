# Member 1 → Whole-team handoff

**Proposed contract for team approval before integration.**

## Pipeline
`message → intent label → metric/action → graph-scoped M1 raw entities → ready/clarify/predict/out-of-scope`

Member 1 exports `Member1Pipeline.parse(message, previous=None)` from `pipeline.py`. The returned dictionary is JSON-serializable, and includes `intent`, `metric`, `entities`, `status`, `missing`, `ambiguous`, and classification diagnostics as applicable.

## Example
Input: `Who won the 2019 German Grand Prix?`

Output (verified locally against supplied CSVs):

```json
{
  "status":"ready",
  "intent":"race_results",
  "metric":"winner",
  "entities":{"year":2019,"race_id":1020,"circuit_id":10},
  "missing":[],"ambiguous":[],"needs_clarification":false
}
```

## Member 2
- For each `(intent, metric)` in `intent_specs.py`, define *parameterized* Cypher (or explicitly mark unsupported variants before finalizing labels).
- Join the same MS2 graph schema: Driver, Constructor, Circuit, Season, Race, Status, Result, Qualifying, PitStop; do not alter labels/relationships.
- Confirm stat definitions: GP-only points (excluding sprints), podium finish positions 1–3, grid gains calculated with well-defined classified entries, shared-drive duplicates and `\\N` handling, reliability classified-finish rule, tie behavior, year ranges inclusive.
- Confirm which >=6 question families are new vs MS2 five verification queries. Avoid duplicating `constructor reliability`, historical `driver season points/wins`, and `team changes` as the only examples of novelty.

## Member 3
- Use returned `intent`, `metric`, `entities`, and the results of Member 2 retrieval as LLM context.
- Never supply answers not present in retrieved Neo4j rows.
- Member 3 owns comparing >=3 language models and zero/few-shot evaluation.

## Member 4
- Build UI for `ready`, `clarify_intent`, `clarify_metric`, `clarify_entities`, `prediction_view`, and `out_of_scope`.
- Store session `{intent,metric,entities}` and display cache.
- Pass the session into `parse` on new messages; do not clear it for out-of-scope questions.
- Route prediction to editable pre-race features and MS1 model; Member 1 does not produce podium probability.

## Outstanding team decisions (not silently assumed)
- All 12 labels, exact supported metrics and Cypher templates.
- Which graph metric counts as each of the ten PDF question types.
- Confidence threshold and runner-up margin after development testing.
- Naming/alias policy for historically renamed constructors and same-surname drivers.
- Member 4's exact behavior when a clarification answer arrives.
