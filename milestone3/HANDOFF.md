# Milestone 3 shared agent handoff

Last verified: **2026-12-06 (Africa/Cairo)**. Branch: **`MS3`**.
Overall state: **not submission-complete**; the integrated app and real-data
evaluations are still pending.

This is the working snapshot for all four members and their agents. Read the
repository [implementation contract](../AGENTS.md) and, if available, the
course's `Acl ms3.pdf` for requirements. This file records what is implemented
and observed; it does not replace either source of requirements.

## How to maintain this handoff

1. At the start of work, read this file and run `git status --short`. Do not
   overwrite another member's uncommitted work.
2. After a meaningful change, update the relevant member row and the
   integration/verification sections. State what was **verified** and what is
   merely **planned**. Add a dated note to the change log below.
3. Record changed paths, tests run, live checks and their limits, blockers, and
   the next owner. Do not paste API keys, passwords, `.env`, raw runtime logs,
   or local machine paths into this file.
4. Keep this snapshot concise. Move detailed design and results into the
   relevant `docs/` or `evaluation/` file and link them here.

## Current status at a glance

| Area | Owner from PDF | Verified now | Next work |
| --- | --- | --- | --- |
| Intent and entities | Member 1 | The `member1/` package implements 12 labels, rule/embedding/hybrid classifiers, graph-scoped entity resolution from M1 raw CSVs, follow-ups, tests, and recorded evaluations. Its 21 tests and the 50-case Member 1-to-Member 2 offline route check pass. The older `src/intent_rules.py`, `src/intent_neural.py`, and `src/entities.py` remain scaffolds. | Review classifier errors and alias/follow-up limits; integrate the package into the app and add a full pipeline test. The real embedding model's recorded results were not rerun in this workspace. |
| Graph retrieval and prediction | Member 2 | All 37 templates use team-approved counting policies and execute by default. The post-approval live run passed 47/47 cases against CSV gold; 50/50 rule-mode routes and 74 M3 tests pass. The saved LightGBM model, pre-race feature builder, SHAP and optional date-bounded graph context are available. | Connect the callable contracts to Members 3 and 4. See the [Member 2 guide](docs/member2_integration.md). |
| LLM layer | Member 3 | Grounded prompt, OpenRouter adapter, fixed three-model list, comparison collector, demo scripts, docs, and 9 focused mocked tests exist. A small live demonstration succeeded. | Run zero/few-shot comparison on real retrieved rows; score correctness, faithfulness, refusal, explanation fidelity, latency/tokens; prepare 40-answer two-rater sheet and before/after improvement. |
| State and integration | Member 4 | `app.py` is a Streamlit shell. `src/session_state.py`, `src/tracing.py`, and `src/graph_visualization.py` are scaffolds. | Connect all stages, build chat/prediction views, clarification and follow-ups, visible cache, graph trace, turn logs, validation, and mocked end-to-end tests. |

The PDF assigns the final report across the team. Every member must be able to
explain the full question-to-answer pipeline. **Milestone 2** refers to the
earlier graph project; **Member 2** refers to a person implementing M3 retrieval
and prediction. Do not conflate them.

## What is already in the repository

- Existing Milestone 2 schema lives in [`../milestone2/Create_kg.py`](../milestone2/Create_kg.py).
  It is immutable for M3. See `AGENTS.md` for labels, relationship directions,
  lookup properties, and Cypher rules. M3 must not require the ignored root
  `data/` directory; the versioned raw source is `../milestone1/data/raw/`.
- Real M1 inference files are tracked under [`artifacts/`](artifacts/): model,
  preprocessing, metadata, feature specification, SHAP background and global
  importance, plus a known-prediction fixture. `model_metadata.json` specifies
  the 15-feature order and **0.29** threshold. The M3 prediction and
  feature builder load local artifacts and versioned raw history.
- The current Part 3 runtime files are [`src/grounded_answer.py`](src/grounded_answer.py),
  [`src/openrouter_client.py`](src/openrouter_client.py),
  [`src/llm_models.py`](src/llm_models.py), and [`src/settings.py`](src/settings.py).
  `settings.py` reads the OpenRouter key from process environment or the
  ignored root `.env`. Do not commit or print the key.
- Fixed comparison model IDs: `liquid/lfm-3-1.7b:free`,
  `baidu/ernie-5.5-flash-preview:free`, and
  `nvidia/nemotron-3-ultra-550b-a55b:free`. Free availability and rate limits
  can change. The `openrouter/free` router was used only for a connection check,
  because it does not fix the model identity.
- [`evaluation/evaluate_llms.py`](evaluation/evaluate_llms.py) collects answer,
  latency, prompt, and token records for at least three models under zero-shot
  and few-shot styles. It **does not yet score** quality metrics. See
  [`docs/llm_contract.md`](docs/llm_contract.md) for the LLM interface.
- Member 1's current API is
  `from milestone3.member1.pipeline import Member1Pipeline`, then
  `Member1Pipeline(mode='rule').parse(message, previous=state)`. See
  [`member1/TEAM_HANDOFF.md`](member1/TEAM_HANDOFF.md) and
  [`member1/INTENT_CONTRACT.csv`](member1/INTENT_CONTRACT.csv). The registered
  graph `(intent, metric)` combinations have matching Member 2 templates.
  Entity names and aliases come from `milestone1/data/raw/`; the versioned
  `milestone2/` CSV ID sets only limit resolution to nodes in the current graph.
  No duplicate raw data is committed. The M1 raw files also include 2025–2026
  races that the current graph lacks, so those IDs are excluded.

## Actual test flow versus intended app flow

The Member 3 LLM checks so far used **fabricated demonstration rows**, not Neo4j:

```text
scripts/check_openrouter.py                 -> one openrouter/free request
scripts/compare_demo_llms.py                 -> fixed model IDs
  -> evaluation/evaluate_llms.py             -> same case/prompt per model
  -> src/grounded_answer.py                  -> persona/context/task prompt
  -> src/openrouter_client.py + settings.py  -> HTTPS request and local key
  -> ignored logs/demo_llm_comparison.jsonl  -> raw answer/usage records
```

The intended app flow, **not yet implemented end to end**, is:

```text
app.py -> Member 1 intent/entities -> Member 4 session and clarifications
       -> Member 2 named Cypher template -> Neo4j named rows
       -> GroundingContext -> Member 3 two selected models
       -> Member 4 answer columns, retrieval trace, and JSONL turn log
```

The integration boundary for Member 3 is `GroundingContext(question, intent,
entities, rows, scope)` with named row mappings and explicit data scope.
`compare_models(context, (model_a, model_b), client)` gives two answers for the
same prompt. An empty result or out-of-scope intent bypasses the API. On an API
failure, the visible error is exactly `API connection error` and the answer
falls back to retrieved facts. The LLM never selects or executes Cypher.

The prediction backend provides the saved-model probability, class, manual
validation, historical outcome metadata, and local SHAP. The Streamlit
prediction view is part of Member 4 integration.

## Verification and limits

- `python -m unittest discover -s milestone3/tests -v` passed **9 tests** on
  2026-11-29. Those tests cover the grounded answer and OpenRouter adapter with
  mocked provider responses. Other test files are currently documentation-only
  placeholders; passing 9 tests does not validate the whole application.
- `python -m unittest discover -s milestone3/member1/tests -v` passed **20
  tests** on 2026-12-04, including a mocked regression test for both evaluation
  import paths. Root-level import and the rule-mode demo also worked.
  The saved 60-question final results report rule 24/60, embedding 36/60, and
  hybrid 43/60; their CSV and confusion-matrix counts agree. The embedding
  dependency was unavailable locally, so neural inference was not rerun here.
  The root-level embedding/hybrid commands now reach dependency loading and
  give the installation instruction instead of a package import error.
- A live `openrouter/free` request succeeded. The user also ran
  `python -m milestone3.scripts.check_openrouter` and reported `Connection: OK`.
- Three fixed model families answered one identical **zero-shot demonstration**
  question correctly. See the labelled
  [demo report](evaluation/results/demo_llm_comparison_2026-11-29.md). The
  first run tried Gemma, which returned HTTP 429 on the comparison prompt;
  Baidu was then checked separately with the same serialized prompt and rows.
  The ignored local JSONL includes both failed and successful attempts. These
  observations are not real-data evaluation scores or a model ranking.
- Member 2 saved the [retrieval QA](evaluation/results/member2_retrieval.json)
  and [prediction checks](evaluation/results/member2_predictions.json).
- No model-quality scoring, two-rater sheet, or integrated UI check has been
  completed in M3.

## Working-tree and setup notes

- Part 3 work is committed in `7b4cf02`; Member 1's work is in `90376b1` and
  `a966a7d`; the Member 1 import fix is in `a8b86ef`; Member 2's implementation
  is in `134a64b`. The current policy-approval edits are local and uncommitted.
  The shared `milestone3/README.md` explains the approved query support,
  current app shell, and component checks. Inspect `git status` before editing
  or committing.
- `.env`, `milestone3/logs/`, Python caches, and root `data/` are ignored by
  [`.gitignore`](../.gitignore). Recreate local credentials from
  [`.env.example`](../.env.example); never copy secrets into the repository.
- Dependencies are listed in the **root** [`requirements.txt`](../requirements.txt).
  The app command is `streamlit run milestone3/app.py`, but at present it shows
  only the scaffold message. From a fresh clone, do not claim M3 is runnable
  end to end until Member 4 integration and tests are complete.
- Unit tests must mock paid APIs and the remote graph. The manual demo scripts
  make real API requests and should be run intentionally; they are not used by
  the normal Streamlit app.

## Change log

- **2026-12-06 - Member 1 entity-source compatibility fix.** Updated
  `member1/entities.py` to read names and aliases from versioned M1 raw CSVs
  while limiting results to graph IDs from the versioned M2 CSVs. Added a
  newer-race boundary check in `member1/tests/test_integration_edges.py` and
  updated Member 1 provenance notes. The common graph records have the same
  fields used for entity resolution, while M1 has later entities absent from
  the graph. Verification: 21 Member 1 tests, 74 M3 tests, and 50/50 offline
  routing cases pass with no CSV fixture failures. Member 4 still needs an
  app-level integration check.

- **2026-12-06 - Team approval of Member 2 graph metric policies.** The user
  accepted the documented counting rules, including no 100-entry minimum for
  a single-constructor reliability result. Promoted all 24 pending templates
  in `src/cypher_templates.py`, updated the 30 affected QA case expectations
  in `evaluation/graph_retrieval_qa.json`, and changed the evaluator to use the
  default client and engine. Updated registry/retrieval/client tests,
  `docs/intent_catalog.md`, `docs/member2_integration.md`, and `README.md`.
  Fixed the Neo4j client to read the ignored root `.env`, matching the LLM
  client and project setup. Verification: 74 M3 tests, 50/50 rule-mode routes,
  and 47/47 read-only live cases across all 37 approved templates pass with no
  CSV fixture failures; see the
  [retrieval report](evaluation/results/member2_retrieval.json). The connection
  was checked using local-only credentials, which are not versioned. Next owner:
  Member 4 integrates the default approved path; Member 3 runs real-row LLM
  evaluation.

- **2026-12-06 - Member 2 Batch 7 target selection and artifact verification.**
  `src/pre_race_features.py` now resolves target grid and constructor without
  finishing order and refuses conflicting entries such as Farina at race 792.
  Completed results retain MS1 canonicalization for earlier-date aggregates.
  The notebook replay matched all 500 saved training-background rows across
  15 features versus 262 from the archived CSV. Constructor form retains the
  notebook rule. Updated the SHAP interpretation and two prediction test
  modules. The refreshed prediction report preserves the five probabilities,
  labels and actual outcomes. All 63 focused Member 2 tests, `py_compile`, and
  `git diff --check` pass. The [integration guide](docs/member2_integration.md)
  records the sample comparisons, prediction payload, and checklist for
  confirming the 24 pending templates. Retrieval results still reflect the
  Batch 5 live run. Next work is team policy confirmation and the explanation
  and UI handoff.

- **2026-12-06 - Member 2 Batch 5 evaluation and integration handoff.** Replaced
  24 placeholder fixtures with independent MS2 CSV calculations, added follow-up
  and refusal/clarification checks, and compared complete live rows and
  columns for all 37 templates. Validated fact-specific graph evidence for
  16 detail cases. Canonical grid and head-to-head selection cover shared
  Result records. Pending metrics require explicit development opt-in.
  Manual point inputs now support fractions. The
  [integration guide](docs/member2_integration.md) has the callable interfaces,
  dependencies, evaluation commands, errors and policy limits. See the saved
  reports for the separate routing, live retrieval and local SHAP results.
  The 60 focused Member 2 tests, `py_compile`, and `git diff --check` pass.

- **2026-12-06 — Member 2 Batch 4 local explanations and graph context.**
  Added `src/prediction_explanations.py` with saved-model TreeExplainer output
  for the exact imputed, unscaled 15-feature row: positive-class raw-score
  base value, every signed contribution/value, saved global importance,
  top positive/negative contributors, and raw-score/probability additivity
  checks. The result labels attributions as non-causal. Added the fixed,
  parameterised read-only `Neo4jReadOnlyClient.fetch_prediction_context()`;
  it returns bounded driver, constructor, and circuit evidence strictly before
  the scored race date with parameters and Cypher trace, separate from inputs.
  `PredictionExperience` combines historical/manual prediction and SHAP, plus
  optional graph context for Member 4. The five checked historical cases have
  additivity-valid explanations and 4/5 outcome agreement; driver 579/race
  803 is the documented false positive, not a generalization score. SHAP was
  installed only in `.venv`; no artifacts, data, graph state, or `.env` changed.

- **2026-12-06 — Member 2 Batch 3 saved-model prediction implemented.** Added
  `src/pre_race_features.py` and `src/prediction.py`: M1's deterministic
  `(raceId, driverId)` canonical Result selection, nationality mapping,
  qualifying fallback, strictly-earlier-date season/form statistics, validated
  complete manual inputs, and saved LightGBM inference through the tracked
  median imputer only (no scaler). The Member 4 callable surface is
  `PodiumPredictionService().predict_historical(driver_id=..., race_id=...)`
  or `.predict_manual(feature_values)`; each serialisable result exposes the
  15 ordered features and provenance, threshold 0.29, probability/class, and
  keeps historical actual outcome outside model inputs. Five historical cases
  (both predicted classes) and exact processed-table feature checks pass in
  `tests/test_prediction.py`. Batch 4 must add local SHAP/LIME; the strict
  date rule can differ from notebook round ordering only if the data later
  contains multiple races on one date.

- **2026-12-06 — Member 2 Batch 2 semantics and grounding adapter.** Circuit starts now use positive grids rather than classified-only status; pit counts/averages require race-level pit coverage; Q3 returns zero only for an existing driver-season qualifying set and otherwise no row. Added `src/retrieval_trace.py` and a bounded parameterized evidence query that supplies Member 3-compatible grounding fields plus real graph evidence; out-of-scope requests produce no trace. The 13 established CSV gold checks remain complete; expansion to full independent gold for the 24 proposed-policy templates remains outstanding.

- **2026-12-06 — Member 2 Batch 1 development retrieval policies enabled.** All 37 templates are executable for development testing while 24 retain `pending_team_approval` metadata and explicit proposed-policy notes. Added bounded Circuit direct projections, classified-only averages/grid filters, deterministic constructor result selection, explicit Q3 coverage counts, and zero pit-stop counts for Result-backed drivers. Read-only live smoke validation executed all 37 templates without an error; the existing 13 CSV-gold templates remain validated. Team confirmation is still required for the 24 policy-dependent metrics.

- **2026-12-06 — Member 2 live graph retrieval validation completed.** Production connectivity, M2 node/relationship totals, all labels, relationship directions, and property types matched the graph builder. All 13 approved templates executed through `RetrievalEngine` and `Neo4jReadOnlyClient` with CSV-consistent results; the approved no-data QA case returned `empty_result`. The 24 pending templates were not executed. Three approved direct Circuit property projections return correctly through unique IDs but do not satisfy the project rule requiring an aggregation or `LIMIT`; no template was changed during validation.

- **2026-12-06 — Member 2 Neo4j configuration precedence corrected.** `NEO4J_*` process variables now explicitly override configuration; `.env` values using either supported naming convention take the next priority; generic process names are fallback-only, and Windows `USERNAME` is never accepted as the database username. Sixteen mocked client tests pass. A production `Neo4jReadOnlyClient.verify_connectivity()` check succeeded with the shared `.env`; it executed no Cypher.

- **2026-12-06 — Member 2 offline graph-retrieval QA evaluation added.** Added a 38-case versioned dataset and an offline evaluator covering all 37 templates plus a CSV-verified empty result. It runs Member 1 rule-mode parsing and Member 2 routing against a fixture client, recomputes 14 approved-template facts from M2 CSVs, and confirms all 24 pending templates remain non-executing. Current offline results are 38/38 cases passed with 100% intent, metric, entity, template, parameter, status, and scored-gold accuracy. This is not live Neo4j validation; Aura remains unverified.

- **2026-12-06 — Member 2 retrieval engine hardening completed locally.** `src/retrieval_engine.py` now returns stable `invalid_parse` outcomes for non-mapping or incomplete ready payloads and a non-executing `integration_error` for a future registry parameter without an entity mapping. `tests/test_retrieval_engine.py` now covers real rule-mode Member 1 payloads, all 37 template parameter mappings, malformed payloads, unmapped test-only template parameters, and explicit configuration/authentication/connection/query errors. Thirteen engine, 13 registry, and 14 client mocked tests pass; no Aura or graph query was executed.

- **2026-12-06 — Member 2 retrieval engine implemented locally.** Added `src/retrieval_engine.py` and mocked `tests/test_retrieval_engine.py`. The engine accepts Member 1's `parse()` payload, passes only declared canonical IDs/years to approved templates, returns structured success/empty/error/routing results, and never accepts arbitrary Cypher. Nine focused engine tests, 13 template tests, and 14 client tests pass. No Aura connection or database query was executed.

- **2026-12-06 — Member 2 read-only Neo4j client implemented locally.** Added `src/neo4j_client.py` with lazy driver lifecycle, local `milestone3/.env` loading, approved-template-only managed read transactions, serialisable results, and sanitised error types. Added mocked `tests/test_neo4j_client.py`; focused client and registry tests pass without a graph connection. Aura remains unverified and no database query was executed.

- **2026-12-06 — Member 2 registry correction pass.** Refined pending pit-stop averaging to prevent multiplication from duplicate Result rows, added strict unexpected-parameter, type, value, and range validation, and expanded focused tests. CSV inspection found 71 duplicate `(raceId, driverId, constructorId)` Result groups, so constructor points/wins/podium templates are now pending rather than approved. The focused 13 registry tests and `py_compile` pass. A broader M3 test discovery run has one unrelated Windows temporary-file permission error in `test_settings_prefers_process_env_and_reads_ignored_file`; all other 21 tests pass. No Aura connection or Cypher execution occurred.

- **2026-12-06 — Member 2 template registry implemented locally.** Added 37 deterministic parameterised read-only Cypher contracts in `src/cypher_templates.py`, preserving Member 1's exact ten graph intent labels and metric names. Added nine focused static tests in `tests/test_templates.py` for coverage, lookup, missing parameters, approval gating, read-only invariants, and result metadata. No Aura connection or graph mutation was attempted. Pending templates must not execute until the documented team decisions are approved.

- **2026-12-04 — shared README corrected locally.** Restored app setup and
  component-check instructions, linked the handoff and Member 1 contract, and
  clarified that Member 1 defined the intents while Member 2 must implement
  matching retrieval. The app remains a shell.
- **2026-12-04 — Member 1 evaluation import fixed locally.** Replaced the
  remaining folder-local imports in `member1/evaluate.py`, corrected root-level
  commands and the missing-dependency message, and added a mocked regression
  test. All 20 Member 1 tests pass. Neural inference remains unverified here
  until `sentence-transformers` is installed; the final test set was not rerun.
- **2026-12-04 — Member 1 follow-up reviewed.** Commit `a966a7d` fixed the
  root pipeline import and removed four duplicate CSV files. Verified 19
  Member 1 tests and root demo; identified remaining evaluation CLI import,
  quick-start, shared README, and intent-contract coordination work. Next
  owners: Member 1 for CLI/docs; Members 1–2 for contract agreement; Member 4
  for app integration.
- **2026-11-29 — shared handoff created.** Captured the four-member ownership,
  tracked M1 artifacts, current Part 3 implementation and live demo, 9 passing
  mocked tests, placeholders, uncommitted files, and remaining integration and
  evaluation work. Next owners: Members 1 and 2 for real intents/retrieval;
  Member 4 for app integration; Member 3 for real-data LLM evaluation.
