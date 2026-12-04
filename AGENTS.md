# Milestone 3 implementation contract

## Shared agent handoff

- Read `milestone3/HANDOFF.md` before starting Milestone 3 work. It records the
  current implementation state and cross-member dependencies; this contract
  and the milestone PDF remain the requirements source of truth.
- After a meaningful implementation or evaluation change, update the handoff's
  status, changed files, verification evidence, and next steps. Keep facts
  separate from planned work, preserve other members' notes, and never include
  credentials or local-only data.

## Scope and source of truth

- Build new application code only in `milestone3/`. Preserve the existing
  Milestone 1 and Milestone 2 work unless an explicitly approved compatibility
  fix is necessary.
- The Milestone 2 Neo4j schema is immutable. Do not rename or remove labels,
  properties, or relationships, and do not extend the graph to manufacture
  Milestone 1 pre-race features.
- Raw data source: `milestone1/data/raw/`. The ignored root `data/` directory
  is local-only and must never be required by the Milestone 3 application.
- Never commit credentials, `.env`, local configuration, runtime logs, caches,
  or duplicate raw data. Do commit source code, test cases, evaluation inputs,
  reports, and real inference artifacts.

## Neo4j graph contract

Use the following existing labels and relationship directions from
`milestone2/Create_kg.py`:

```text
(Race)-[:AT_CIRCUIT]->(Circuit)
(Race)-[:IN_SEASON]->(Season)
(Result)-[:FOR_RACE]->(Race)
(Result)-[:BY_DRIVER]->(Driver)
(Result)-[:FOR_CONSTRUCTOR]->(Constructor)
(Result)-[:HAS_STATUS]->(Status)
(Qualifying)-[:FOR_RACE]->(Race)
(Qualifying)-[:BY_DRIVER]->(Driver)
(Qualifying)-[:FOR_CONSTRUCTOR]->(Constructor)
(PitStop)-[:FOR_RACE]->(Race)
(PitStop)-[:BY_DRIVER]->(Driver)
```

Important lookup fields include:

- `Driver`: `driverId`, `forename`, `surname`, `driverRef`, `code`.
- `Constructor`: `constructorId`, `constructor_name`, `constructorRef`.
- `Circuit`: `circuitId`, `circuit_name`, `circuit_loc`, `circuit_country`.
- `Race`: `raceId`, `name`, `year`, `round`, `date`.
- `Season`: `year`.
- `Result`: `resultId`, `position`, `positionOrder`, `grid`, `points`, `laps`,
  `fastestLap`, `fastestLapTime`, `fastestLapSpeed`.
- `Qualifying`: `qualifyId`, `position`, `q1`, `q2`, `q3`.
- `PitStop`: `eventId`, `stop`, `lap`, `duration`, `milliseconds`.
- `Status`: `statusId`, `status`.

## Retrieval rules

- The LLM must never write, select, modify, or execute Cypher.
- Put every supported question family in `src/cypher_templates.py` as a named,
  deterministic, parameterised template. Never interpolate user text into a
  Cypher string.
- Return named columns only. End every template in an aggregation or `LIMIT`
  so LLM context stays small.
- Support at least 10 total intents: graph-question families plus separate
  `out_of_scope` and `podium_prediction` intents. Cover each required course
  category, include at least 3 multi-hop types, at least 2 multi-entity types,
  and at least 6 types new relative to the five M2 verification queries.
- Register each intent's required entity slots, template name, output schema,
  example phrasing, and result meaning in `docs/intent_catalog.md`.
- An empty query result is a valid outcome: say the graph has no data. Do not
  ask a model to fill it from outside knowledge.
- For graphical results, retain nodes, edges, and relationship statements for
  the UI. Aggregated scalar results need only their value and scope.

## Intent, entities, and session state

- Implement both rule-based classification and one neural approach (embedding
  similarity or LLM classification) on the same labels.
- Build at least 50 labelled intent examples, including out-of-scope questions,
  with at least four genuinely different questions per intent. Evaluation
  phrasings must differ from classifier seed examples.
- Embedding classification needs both a minimum score and a best-vs-second
  margin. Low confidence triggers clarification; similarity alone must not
  label a question out of scope.
- Resolve drivers by full name or surname; constructors by canonical name,
  short name, or compact alias; circuits by name or city; and races by GP name
  plus year. Missing or ambiguous required entities always trigger a question,
  never a guess.
- Store `last_intent` and resolved entity slots in session state. Follow-ups
  reuse them and replace only slots explicitly mentioned by the new message.
  Out-of-scope turns never clear the cache. Display the cache in the UI.

## Milestone 1 prediction contract

- The app loads—not retrains—the final M1 model and its complete preprocessing
  from `milestone3/artifacts/`.
- Before implementing inference, export and version these real artifacts:
  `podium_model.joblib`, `preprocessing.joblib`, `model_metadata.json`,
  `feature_spec.json`, `shap_background.npy`, and
  `shap_global_importance.json`.
- `model_metadata.json` is the source of truth for model id, class mapping,
  exact feature order, and decision threshold. Never silently substitute 0.5.
- The M1 notebook currently uses these 15 feature columns, in order:

```text
grid
qual_position_imputed
grid_penalty
qual_missing
is_front_row
driver_age
driver_season_pts_before
driver_season_podiums_before
driver_season_races_before
constructor_season_pts_before
constructor_season_races_before
driver_form_podiums_last5
constructor_form_podiums_last10
driver_career_starts
is_home_race
```

- `src/pre_race_features.py` must reproduce the M1 feature definitions and
  leakage rules using only information strictly available before the scored
  race. Do not use a race's outcome, standings after that race, or future rows.
- `feature_spec.json` must define a human label, input type, unit, valid range,
  default, and validation message for every manually entered feature.
- Refuse invalid or missing manual inputs without returning a probability.
- Compute SHAP and/or LIME locally for the scored row using the same compatible
  setup as M1. Explain contribution as model reliance, never causal effect.
- Prediction-supporting graph facts must be restricted to races strictly before
  the scored race date.

## LLM and answer-grounding contract

- LLM prompts have three explicit sections: persona, context, and task.
- Context contains only the user question, detected intent, resolved entities,
  and retrieved rows/local explanation values. The answer may not introduce a
  number, name, feature, or fact absent from that context.
- State the data scope and exclusions. Quote numerical values exactly as passed.
- For a failed or unavailable LLM request, display exactly `API connection
  error` as the error and render a direct factual fallback from retrieved rows.
- The UI compares two user-selected models side by side for the identical
  question and retrieved context. The written evaluation compares at least
  three models and zero-shot versus few-shot prompts on identical inputs.
- Keep API keys only in `.env`; `settings.py` reads them without printing them.

## Interface, trace, and logging

- `app.py` provides two views: chat and prediction.
- Chat shows conversation history, clarification turns, model IDs, visible
  entity cache, answer comparison, and the retrieval trace for in-domain turns.
- A retrieval trace includes intent, entities, template name, Cypher text and
  parameters, raw results, and—when relevant—a graph drawing, node table, edge
  table, and relationship statements.
- Out-of-scope answers expose no retrieval trace.
- Prediction shows prefilled/default values distinctly, editable validated
  inputs, probability, predicted class, actual finish when known, a local
  SHAP/LIME plot, and a non-causal plain-language explanation.
- Log every turn to ignored JSONL files in `milestone3/logs/`: user message,
  intent, entities, template, Cypher, parameters, results, prompt, answer,
  model ID, latency, and input/output token counts. Never log secrets.

## Tests, evaluation, and documentation

- Unit tests must mock Neo4j and LLM requests; no test may require live
  credentials, a paid API, or a mutable remote graph.
- Test entity ambiguity, missing slots, alias resolution, cache replacement and
  retention, template parameter construction, empty results, API fallback,
  form validation, artifact loading, and a mocked end-to-end QA path.
- Maintain at least 30 QA evaluation items spanning question types, ambiguous
  names, follow-ups, out-of-scope questions, and empty results. Gold facts are
  generated by the correct template at evaluation time, not hand-entered.
- Maintain at least 5 prediction explanation cases, including predicted podium
  and predicted non-podium outcomes.
- Report classifier accuracy/confusion matrices; LLM correctness, faithfulness,
  out-of-scope refusal, explanation fidelity, latency, and token counts; and a
  two-rater 1–5 fluency sheet for 40 model answers with causal-language flags.
- Document error analysis by intent, entity, query, model row-reading, and
  hallucination stages. Include zero/few-shot results, one before/after
  improvement, remaining limitations, and reproducible run instructions.

## Definition of done

A module is not done until it has focused tests, user-visible error handling,
and documentation where required. The Milestone 3 submission is not done until
the app runs from a fresh clone with documented setup, model artifacts load
without retraining, all required evaluation inputs/scripts are versioned, and
the README explains refused question types, feature computation, and unchanged
graph schema.
