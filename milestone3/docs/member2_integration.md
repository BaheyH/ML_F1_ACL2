# Member 2 integration and evaluation

## Retrieval and grounding

Use the repository root and the dependencies listed in `requirements.txt`.
Rule-mode parsing and offline QA use the Python standard library and `neo4j`.
Live reads use the shared Neo4j configuration. Prediction uses `pandas`,
`numpy`, `scikit-learn`, `lightgbm` and `joblib`. Install `shap` for local
explanations and the app's plotting dependencies for rendering. The model,
imputer and global importance are loaded from the tracked M3 artifacts.
Historical features read the tracked M1 raw CSVs.
The verified environment used Python 3.12.10, Neo4j driver 6.4.1,
pandas 3.1.2, NumPy 2.5.5, scikit-learn 1.9.1, LightGBM 4.7.0,
joblib 1.6.0 and SHAP 0.54.1.

```python
from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.grounded_answer import GroundingContext, compare_models
from milestone3.src.neo4j_client import Neo4jReadOnlyClient
from milestone3.src.retrieval_engine import RetrievalEngine
from milestone3.src.retrieval_trace import grounding_payload, retrieval_trace

parser = Member1Pipeline(mode="rule")
question = "Show qualifying positions from the 2019 German Grand Prix."
parsed = parser.parse(question, previous=previous_parse)  # None on the first turn

with Neo4jReadOnlyClient() as graph:
    result = RetrievalEngine(graph).retrieve(parsed)
    trace = retrieval_trace(graph, parsed, result)
    context = GroundingContext(**grounding_payload(question, parsed, result))

if result["status"] in {"success", "empty_result", "out_of_scope"}:
    comparison = compare_models(context, (model_a, model_b), answer_client)
```

Member 4 retains the last ready parse per conversation, including `intent`,
`metric`, and `entities`. Preserve it through refusals and clarifications.
Display the parser's clarification choices or prompt when requested.
`prediction_view` routes to the prediction UI. Handle graph errors and any
future `pending_approval` with the returned message instead of calling the LLM.
Member 3 receives the question, intent, resolved entities, named rows, and
scope. Its existing comparison function handles empty results and refusals
without an LLM call.

The retrieval result contains `status`, `intent`, `metric`, `template_name`,
`parameters`, `columns`, `actual_columns`, `rows`, `row_count`,
`policy_status`, `error_code`, and `message`. A successful detail trace
adds registered Cypher, bound values, raw rows, row-indexed supporting paths,
deduplicated node and edge tables, and directed relationship statements.
Each path is matched to the returned race/driver/position, stop event, or
circuit fact with its projected values. Scalar and derived table outputs use
the result and scope. A trace with incomplete or unavailable evidence still
retains the raw result and signals its `evidence_status`. An out-of-scope
turn returns `None` for the trace.

All 37 current templates are approved and run through the default client and
engine. The development override remains available for future unconfirmed
templates. Display the template policy status in retrieval traces.

## Assignment coverage

- Ten graph intents cover the seven PDF categories. See the [intent catalogue](intent_catalog.md) for all 37 named templates, slots, columns and result meanings. The QA set has four or more distinct questions per graph intent, plus clarification, out-of-scope, prediction routing and an in-session follow-up. The PDF gives two ways of counting the total intents. The implementation exceeds either minimum.
- Multi-hop examples include driver season wins (Driver–Result–Race–Season), driver circuit podiums (Driver–Result–Race–Circuit), and qualifying head-to-head (Driver–Qualifying–Race–Qualifying–Driver).
- Multiple-entity examples include driver and circuit for circuit podiums, two drivers for head-to-head, and driver and race for pit-stop detail. Years do not need to be counted as entities to meet this requirement.
- Distinct question types absent from M2's five verification queries include race podium, circuit location, pole sitter, Q3 appearances, grid gain, fastest pit stop, and season driver count. M2 overlaps remain in season points/wins, reliability, teammate race comparison, circuit starts/wins/average finish, and primary-constructor changes. The new-type count applies to concrete question families, because broad intent buckets also contain related existing metrics.
- All registered templates bind values as parameters, return named columns, and end in an aggregation or explicit limit. The client executes managed read transactions. The graph schema follows MS2.

## Team-approved metric definitions

The team accepted the documented definitions for the 24 formerly pending
templates on 2026-12-06. All 37 templates are now approved. Canonical race
results prefer a positive grid, then the lowest finishing order and lowest
Result ID.

| Templates | Agreed calculation |
| --- | --- |
| Driver season points, wins, podiums, average finish (4) | Sum stored points including shared-drive credits. Use canonical race results for wins and podiums. Average only Finished or plus-lap entries. |
| Driver circuit wins, podiums, average finish, starts (4) | Use the same positional and classification rules. Count positive-grid canonical starts, including retirements. |
| Constructor points, wins, podiums, reliability (4) | Use one canonical result per race, driver and constructor. Shared-car credits cannot be identified uniquely. Reliability shows classified and total entries, using Finished or plus-lap status. No 100-entry threshold applies to a single-constructor result. |
| Race-finish and qualifying head-to-head (2) | Compare shared events. An explicit constructor filters both drivers. |
| Race winner, podium, top 10, classification (4) | Display canonical driver rows with fixed limits. Historical shared-drive ties follow the canonical ordering above. |
| Grid largest gain, largest loss, driver gain (3) | Use grid minus finishing order on classified canonical entries with a positive grid. |
| Average pit-stop count (1) | Include positive-grid starters with zero recorded stops when race-level pit coverage exists. |
| Season points leader and team changes (2) | Sum Grand Prix Result points, excluding sprint points and official tie-breaks. Determine primary constructor by most entries, then lowest ID. Constructor ID changes can include rebrands. |

These are graph-derived statistics with stated historical-data limits, not
official championship standings. In particular, season points leader excludes
sprint points and official tie-break rules; constructor ID changes can include
rebrands. Q3 and pit-stop counts distinguish recorded zero from missing
coverage. Future changes to a definition require updating its query and CSV
oracle, then rerunning the affected live cases.

## Prediction and SHAP interface

```python
from milestone3.src.prediction_explanations import PredictionExperience

experience = PredictionExperience()  # Or pass graph_client=graph for historical evidence.
form = experience.predictor.manual_feature_spec()
prediction = experience.predict_manual(completed_feature_values)
historical = experience.predict_historical(driver_id=579, race_id=803, include_graph_context=False)
```

Build the form from `manual_feature_spec()` in saved feature order. It returns
labels, units, defaults, bounds, input types, and validation messages.
The driver and constructor season points fields accept fractions. Mark defaults
separately from supplied values in the view. Historical prefill is available
from `experience.predictor.feature_engineer.build_historical(driver_id=..., race_id=...)`.
Target selection uses the recorded grid and constructor, independently of the
eventual finish. Multiple records with identical pre-race inputs are accepted.
Conflicting entries, such as Farina at the 1955 Argentine Grand Prix (race
792), raise a clear error. Use manual prediction with confirmed pre-race
values for those cases. Earlier results retain the MS1 canonicalization rule.
Validate the edited fields through `predict_manual`. Catch `PredictionInputError`
for invalid values and `PredictionError` for artifact or inference failures.
The app can display a historical outcome alongside prediction as separate
metadata, including when it enables historical evidence. If an optional graph
call fails, handle the typed `Neo4jClientError` or call with
`include_graph_context=False` to recover the local prediction.

For Member 3, the existing payload supplies `probability`, `threshold`
(0.29), `predicted_class`, `predicted_label`, and `model_input_values`.
Use `shap.top_positive_contributors` and `shap.top_negative_contributors`
for signed local contributions and `shap.feature_contributions[].global_mean_abs_shap`
for saved global importance. Use `graph_context.rows` when available. These
facts are strictly earlier than the scored race date. Keep `actual_outcome`
as separate display metadata.

The signed contributions add to `shap.base_value` to give the positive-class
log-odds score `shap.raw_score`. The sigmoid of that total yields the
probability. Example wording for the saved false positive is “Grid 1 added
about 0.946 to the model's podium log-odds, while career starts subtracted
about 0.095.” Individual magnitudes are log-odds, and the model's reliance on
them does not establish causation.

### MS1 constructor-form provenance

Notebook cells 39 and 61 canonicalize Results. Cell 65 averages the podium
indicator per constructor and event, shifts by one event, and averages up
to ten previous events in date, round, and race-ID order. Cells 81 and 92
train from the in-memory table through 2019 using the saved median-imputation
setup. Cell 149 exports LightGBM and samples the imputed training matrix
with NumPy seed 42 into `shap_background.npy`.

Replaying the feature cells in memory on versioned raw data gave 24,529
training rows. The archived table has the same driver/race keys in the same
order. At the 500 seeded sample positions, applying the saved imputer gives
**500/500** matches to the saved background across all 15 columns for the
notebook replay and **262/500** for the archive. Constructor form alone has
the same match counts. Across the full joined tables, 12,956 of 27,499 rows
differ in constructor form. The archive was last changed before inference
artifact export. Its original generation recipe is undocumented. This
supports using the notebook calculation in Member 2 and locates the observed
discrepancy in the archived table. Hamilton's 2020 Styrian row is in the
validation split, so the training-sample check corroborates the rule rather
than recovering that specific original validation row.

| Driver and race | Member 2 / notebook | Archived |
| --- | ---: | ---: |
| Farina, 1950 British GP | 0 | 0 |
| Hamilton, 2020 Austrian GP (opening round) | 0.7 | 0.7 |
| Hamilton, 2020 Styrian GP (race 1032) | 0.7 | 0.6 |
| Vettel, 2015 Australian GP (first Ferrari race) | 0.05 | 0 |
| Leclerc, 2019 Australian GP (first Ferrari race) | 0.55 | 0.5 |
| Sainz, 2021 Bahrain GP (first Ferrari race) | 0.05 | 0.1 |
| Russell, 2022 Bahrain GP (first round as a full-time Mercedes driver) | 0.65 | 0.7 |
| Alonso, 2023 Bahrain GP (first Aston Martin race) | 0 | 0 |
| Verstappen, 2024 Bahrain GP | 0.55 | 0.7 |
| Leclerc, 2024 Monaco GP | 0.45 | 0.5 |
| Hamilton, 2024 Abu Dhabi GP | 0.2 | 0.2 |

## Reproduce and interpret evaluation

Run from the repository root with the environment active. Omit `--live` for
offline routing and CSV fixture checks. The live command requires the configured
graph and explicitly enables development policies for the comparison.

```powershell
.venv\Scripts\python.exe -m milestone3.evaluation.evaluate_graph_retrieval --live --output milestone3/evaluation/results/member2_retrieval.json
.venv\Scripts\python.exe -m milestone3.evaluation.evaluate_predictions --output milestone3/evaluation/results/member2_predictions.json
.venv\Scripts\python.exe -m unittest milestone3.tests.test_templates milestone3.tests.test_neo4j_client milestone3.tests.test_retrieval_engine milestone3.tests.test_graph_retrieval_evaluation milestone3.tests.test_prediction milestone3.tests.test_prediction_explanations
```

The [post-approval retrieval report](../evaluation/results/member2_retrieval.json)
records 50/50 rule-mode routes and 47/47 live case comparisons across all 37
approved templates through the default client and engine. There were no CSV
fixture failures. The live evaluator runs the question's expected registered template at
evaluation time, then checks all returned columns, ordered rows, counts, and
nulls against independent MS2 CSV calculations. It includes all 20 rows in each
2019 German GP qualifying projection, two correct empty results, 16 matched
detail evidence cases and an out-of-scope turn with zero retrieval calls.
The follow-up after that turn keeps Hamilton and replaces 2021 with 2020.

The saved runs recorded no intent, metric, entity, query or evidence failures
on this set. The build addressed potentially doubled shared-event counts,
noncanonical grid rows, and unrelated trace evidence. The Farina 1955 grid case
and the Moss/Farina shared-race case exercise duplicate Result records.
The Pérez pit and Mazepin Q3 cases verify genuine zero. LLM row-reading and
hallucination are measured by the separate Member 3 evaluation. The retrieval
results apply to the listed canonical bindings and policy definitions.

The [prediction report](../evaluation/results/member2_predictions.json) holds
five driver/race explanations and one manual artifact regression.
All six SHAP decompositions reconstruct the saved-model scores. Four historical
labels match their recorded outcomes. The false positive is driver 579 in race
803 (0.607756). The starting grid was the largest positive contribution
(+0.946 log-odds), and prior career entries supplied the largest negative
contribution (-0.095 log-odds). This is a five-case contract check. Generalization
requires a different evaluation design.
