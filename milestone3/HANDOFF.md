# Milestone 3 shared agent handoff

Last verified: **2026-12-04 (Africa/Cairo)**. Branch: **`MS3`**.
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
| Intent and entities | Member 1 | A separate `member1/` package now implements 12 proposed labels, rule/embedding/hybrid classifiers, CSV-based entity resolution, follow-ups, tests, and evaluation records. Root-level pipeline import and 20 tests pass. The evaluation CLI imports and root-level instructions have been fixed locally. The older `src/intent_rules.py`, `src/intent_neural.py`, and `src/entities.py` remain scaffolds. | Agree on the intent/metric contract with Member 2; install the neural dependency and rerun the development evaluation; integrate the package into the app and add a full pipeline test. |
| Graph retrieval and prediction | Member 2 | Milestone 2 graph builder exists. M3 template, Neo4j, pre-race feature, prediction, and explanation modules are scaffolds. Real M1 inference artifacts are tracked in `artifacts/`. | Implement deterministic parameterised templates for graph intents, read-only retrieval, at least 30 QA cases with template-derived gold facts, prediction and at least 5 explanation cases, error analysis. |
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
  the 15-feature order and **0.29** threshold. The M3 prediction loader and
  leakage-safe feature computation are still unimplemented.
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
  [`member1/INTENT_CONTRACT.csv`](member1/INTENT_CONTRACT.csv). The proposed
  `(intent, metric)` combinations require team sign-off and matching Member 2
  templates. Entity resolution now reads the existing `milestone2/` CSVs, so
  no duplicate Member 1 data is committed. This graph-aligned choice should be
  reconciled with the `AGENTS.md` raw-source rule before final submission.

## Actual test flow versus intended app flow

The live checks so far used **fabricated demonstration rows**, not Neo4j:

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

The separate prediction path loads the saved M1 model, builds only pre-race
features, validates manual values, and shows probability, class, actual finish
when known, and local SHAP/LIME explanation. This path is still pending.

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
- No full graph QA run, model-quality scoring, two-rater sheet, prediction
  inference check, or integrated UI check has been completed in M3.

## Working-tree and setup notes

- Part 3 work is committed in `7b4cf02`; Member 1's work is in `90376b1` and
  `a966a7d`. Local uncommitted changes fix Member 1 evaluation imports and
  root-level instructions. The shared `milestone3/README.md` now explains the
  existing intents, pending query support, current app shell, and component
  checks. Inspect current `git status` before editing or committing.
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
