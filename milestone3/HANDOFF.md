# Milestone 3 shared agent handoff

Last verified: **2026-12-10 (Africa/Cairo)**. Branch: **`MS3`**.
Overall state: **not submission-complete**; the app is integrated, the
270-answer split fluency/causal review and separate correctness/faithfulness
scores are complete, and the saved zero/few-shot comparison supplies a measured
improvement. A full manual UI/fresh-setup review remains. The course wording
does not resolve whether the two raters must score the same answers.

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
| Intent and entities | Member 1 | The `member1/` package implements 12 labels, rule/embedding/hybrid classifiers, graph-scoped entity resolution from M1 raw CSVs, follow-ups, tests, and recorded evaluations. It is integrated into the app; the later singular-`win` regression passes with 22 Member 1 tests and 113 M3 tests. The older `src/intent_rules.py`, `src/intent_neural.py`, and `src/entities.py` remain scaffolds. | Review classifier errors and alias/follow-up limits on independent phrasings. The real embedding model's recorded results were not rerun in this workspace. |
| Graph retrieval and prediction | Member 2 | All 37 templates use team-approved counting policies and execute by default. The post-approval live run passed 47/47 cases against CSV gold; 50/50 rule-mode routes. The saved LightGBM model, pre-race feature builder, SHAP, and optional date-bounded graph context are connected to the app. | Review a manual end-to-end prediction and graph-context run. See the [Member 2 guide](docs/member2_integration.md). |
| LLM layer | Member 3 | The Groq comparison has 270 provider graph answers, 18 app-handled cases, and 30 prediction explanations. The split fluency review is 135/135 for each rater, with 0/270 causal flags. The frozen answer-level review scores graph correctness at 266/270 and faithfulness at 260/270; the narrower top-feature prediction fidelity is 30/30. Paired zero/few-shot faithfulness rises from 128/135 to 132/135, with six fixes and two regressions. The old 120-row CSV remains blank because the full-review labels are stored separately. See the [evaluation guide](evaluation/README.md) and [report](docs/report.md). | Review the single-agent quality judgments and course interpretation of rater overlap. The separate targeted third prompt run was prepared but not executed after automatic approval review rejected sending saved questions/rows to Groq without explicit destination authorization. Member 4 retains the manual UI/fresh-setup check. |
| State and integration | Member 4 | Implemented `src/session_state.py`, `src/tracing.py`, `src/graph_visualization.py`, `src/app_controller.py`, the two-view Streamlit UI in `app.py` (supporting both Groq and OpenRouter providers), and unit/integration/AppTest coverage in `tests/test_session_state.py` and `tests/test_integration.py`. The header and sidebar use the supplied F1 logo asset at `assets/f1-logo.png`. Starter prompts and secondary sidebar controls were simplified and visually reviewed on desktop and mobile. | Finish a manual UI walkthrough and fresh-clone setup check; coordinate report review and the `Milestone3` submission branch. |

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
  [`src/groq_client.py`](src/groq_client.py),
  [`src/openrouter_client.py`](src/openrouter_client.py),
  [`src/llm_models.py`](src/llm_models.py), and [`src/settings.py`](src/settings.py).
  `settings.py` reads separate Groq and OpenRouter keys from process
  environment or the ignored root `.env`. Do not commit or print either key.
- The current default comparison IDs are `openai/gpt-oss-120b`,
  `openai/gpt-oss-20b`, and `qwen/qwen3.8-27b` on Groq. The earlier
  OpenRouter comparison used `liquid/lfm-3-1.7b:free`,
  `baidu/ernie-5.5-flash-preview:free`, and
  `nvidia/nemotron-3-ultra-550b-a55b:free`. Free availability and rate limits
  can change. The `openrouter/free` router was used only for a connection check,
  because it does not fix the model identity.
- [`evaluation/evaluate_llms.py`](evaluation/evaluate_llms.py) collects answer,
  latency, prompt, and token records for at least three models under zero-shot
  and few-shot styles. [`evaluation/score_llm_eval.py`](evaluation/score_llm_eval.py)
  summarizes availability and usage and prepares the earlier qualitative CSV.
  The separate [270-answer quality summary](evaluation/results/groq_llm_quality_summary.json)
  and [paired prompt result](evaluation/results/groq_fewshot_improvement.json)
  now supply the reviewed quality metrics. See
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

The earlier Member 3 demonstration checks used **fabricated rows**, not Neo4j:

```text
scripts/check_openrouter.py                 -> one openrouter/free request
scripts/compare_demo_llms.py                 -> fixed model IDs
  -> evaluation/evaluate_llms.py             -> same case/prompt per model
  -> src/grounded_answer.py                  -> persona/context/task prompt
  -> src/openrouter_client.py + settings.py  -> HTTPS request and local key
  -> ignored logs/demo_llm_comparison.jsonl  -> raw answer/usage records
```

The real-data evaluation now runs `evaluation/run_real_llm_eval.py` after
checking live Cypher rows against independent CSV facts. It uses 47 graph
cases plus empty and out-of-scope cases and saves per-model/shot records under
`evaluation/results/`. The partial run is described in
[`evaluation/results/llm_partial_report.md`](evaluation/results/llm_partial_report.md).

The integrated app flow is:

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
- The complete Groq [automated summary](evaluation/results/groq_llm_auto_summary.json),
  [baseline report](evaluation/results/groq_llm_baseline_report.md), and
  [120-answer zero-shot rating sheet](evaluation/results/groq_llm_human_ratings.csv)
  exist. The older 120-row sheet remains blank; the two 135-answer fluency
  reviews and full 270-answer correctness/faithfulness labels live in separate
  versioned files. The prediction comparison has 30/30 successful records;
  the defined top-local-feature fidelity metric is 30/30, while the report
  records narrower exact-value and prose errors separately. A full manual UI
  walkthrough and fresh-setup check are still pending.

## Working-tree and setup notes

- Earlier Part 3 work is committed in `7b4cf02`; Member 1's work is in `90376b1` and
  `a966a7d`; the Member 1 import fix is in `a8b86ef`; Member 2's implementation
  is in `134a64b`. The shared `milestone3/README.md` explains the approved query support,
  integrated app, and component checks. Inspect `git status` before editing
  or committing.
- `.env`, `milestone3/logs/`, Python caches, and root `data/` are ignored by
  [`.gitignore`](../.gitignore). Recreate local credentials from
  [`.env.example`](../.env.example); never copy secrets into the repository.
- Dependencies are listed in the **root** [`requirements.txt`](../requirements.txt).
  The app command is `streamlit run milestone3/app.py`. The integrated app
  has passed automated checks; a fresh-clone run is still pending.
- Unit tests must mock paid APIs and the remote graph. The manual demo scripts
  make real API requests and should be run intentionally; they are not used by
  the normal Streamlit app.

## Change log

- **2026-12-10 - Report evidence and A4 layout revised.** Updated
  `docs/report.md` with exact verified template outputs for all ten graph
  intents, the deployed rule-classifier rationale and its measured accuracy
  trade-off, the actual 1-5 fluency and causal-language rubric, and five
  individual M1 prediction cases with local SHAP contributions on the
  log-odds scale. No model, graph, or human-rating data changed. Updated
  `docs/report_pdf_fallback.py` so the architecture image sits inside an A4
  portrait report page instead of on a separate landscape cover, then
  rebuilt `docs/Milestone3_Report.pdf`. Updated the README's PDF description.
  Verified all nine generated pages are A4 portrait, the first page embeds
  the architecture image, the required report sections are extractable, and
  the ten graph-template facts plus all five prediction rows match the saved
  evaluation artifacts. `py_compile` and `git diff --check` passed. The
  manual UI/fresh-setup checks remain separate.

- **2026-12-10 - Report qualitative evidence clarified.** Replaced the
  report's discussion of the unused blank 120-row preview with direct links
  to the two completed 135-answer rater files, assignment CSV, and summary.
  The report now states that their 270 manually scored answers include all
  120 required zero-shot question/model answers from four questions per graph
  intent. No ratings were added or changed. Rebuilt the PDF from the revised
  report; manual UI/fresh-setup checks remain separate.

- **2026-12-10 - Corrected architecture image embedded in the report.**
  Added `docs/architecture_system.png` from the supplied infographic after
  moving its empty-results branch to follow deterministic retrieval. The
  image retains the clarification/refusal path, grounded LLM path, prediction
  path, and retrieval trace. Embedded it in `docs/report.md` and rebuilt
  `docs/Milestone3_Report.pdf` with the image on a full A4 landscape cover
  page. The PDF builder now uses the versioned Matplotlib renderer directly,
  so output does not depend on Windows headless browser printing. Verified
  nine PDF pages, an 842 x 595 point landscape cover with the embedded image,
  all report sections and main counts, and Python compilation. The separate
  manual app and fresh-clone checks remain pending.

- **2026-12-10 - Full report PDF generated.** Added
  `docs/Milestone3_Report.pdf` and its reproducible renderer,
  `docs/build_report_pdf.py` with `docs/report_pdf_fallback.py`. The PDF contains the
  current `docs/report.md` text, an embedded architecture diagram, and all
  three final classifier confusion matrices. `milestone3/README.md` links to
  the PDF and the rebuild command. Verified the generated file opens with
  `pypdf` and contains the required report sections; the manual app and fresh
  clone checks remain separate.

- **2026-12-10 - Full saved-answer quality review and report completion.**
  Added `evaluation/materialize_qa_quality_review.py`,
  `evaluation/score_answer_quality.py`, `evaluation/score_prediction_fidelity.py`,
  `evaluation/summarize_fewshot_improvement.py`, and their versioned results.
  The frozen 270 graph answers received answer-level correctness/faithfulness
  labels with per-answer hashes and evidence notes for failures: 266/270
  correct and 260/270 faithful. The defined top-local-feature explanation
  fidelity is 30/30 over five prediction cases; 26/30 quote both top SHAP
  values exactly, and separate prose errors are documented. Faithfulness was
  the weakest zero-shot binary metric (128/135); the saved few-shot examples
  raised it to 132/135 on identical cases/models/rows (six fixed, two
  regressed). Updated `docs/report.md`, `evaluation/README.md`, and `README.md`
  with quality tables, error examples, measured improvement, and limitations.
  A separate targeted third-prompt runner and mocked tests were prepared, but
  no live calls were saved: automatic approval review rejected exporting the
  frozen questions/graph rows to Groq without destination-specific approval.
  The saved zero/few-shot run supplies the reported before/after result; no
  third variant is claimed. Verification: six focused `unittest` cases pass,
  scorer/materializer reproduce all counts; `pytest` was unavailable in this
  Python environment. Next: Member 4 handles the manual UI/fresh-setup check;
  the team reviews the single-agent answer labels and the two-rater wording.

- **2026-12-10 - Corrected quality-metric evaluation scope.** Rechecked the
  milestone wording: correctness and faithfulness belong to the LLM comparison,
  while the 40-question sheet is the separate fluency/causal review. The full
  comparison contains 270 model-generated graph answers (45 cases x three
  models x two prompt styles). Updated `docs/report.md` and `evaluation/README.md`
  to make all 270 the planned correctness/faithfulness scoring scope; this is
  broader than the milestone explicitly mandates. The 18 app-handled records
  and 30 prediction explanations are separate. No final semantic scores are
  claimed. Next: score the 270 against frozen rows consistently.

- **2026-12-10 - Final-report evidence check.** Verified both split rating
  files remain complete at 135/135 and inspected the original 120-row
  zero-shot sheet: it contains zero correctness labels and zero faithfulness
  labels. Added that explicit boundary to `docs/report.md`. The saved exact-fact
  audit and top-feature identity checks remain narrow proxies; no final
  semantic quality rate or measured improvement has been claimed. Next:
  complete those evaluation results before treating the draft as final.

- **2026-12-10 - Clarified full versus subset rating counts.** Each rater
  completed 135 of the 270 distinct graph answers. The original 120-answer
  zero-shot subset divides 57/63 between them; those are subset counts, not
  totals per rater. Updated the report and evaluation guide to describe the
  two-rater overlap question as an interpretation of the course wording,
  rather than a confirmed unmet requirement. Verification: the saved review
  summary reports 135/135 for both raters and 270 unique answers; joining the
  120-row sheet to the assignment CSV confirms the 57/63 subset counts.

- **2026-12-10 - Report status reconciled with completed split ratings.**
  Updated `docs/report.md` and `README.md` to distinguish the completed
  135+135 fluency/causal reviews from the still-blank 120-row qualitative CSV.
  The report now states that semantic correctness/faithfulness, prediction
  explanation review and a fixed-case before/after measurement remain.
  Verification:
  `python -m milestone3.evaluation.full_qa_review --write-summary` reports
  135/135 for each rater; the human summary reports 270 unique answers and
  0/270 causal flags. `git diff --check` passes. Next: Member 3 and the team
  complete the missing quality labels and improvement experiment, then review
  the final report.

- **2026-12-10 - Rater 2 completed the assigned review and paired summary generated.**
  Rater 2 completed all `135/135` assigned fluency/causal reviews in
  `evaluation/results/groq_full_qa_rater_2.json` (mean fluency `3.92`,
  histogram `{3: 11, 4: 124}`, `0/135` causal flags). Updated
  `evaluation/review_full_qa_app.py` so clicking **Save and continue** advances
  cleanly to the next answer, scrolls back to the top, and keeps retrieved
  rows in a compact scrollable container. Generated the paired 270-answer
  summary in `evaluation/results/groq_full_qa_human_summary.json` (combined
  fluency means `3.84`–`4.22`, `0/270` causal flags) and updated
  `docs/report.md` with the combined results table (keeping the disjoint
  non-overlapping scope explicit). Verification: `py_compile`, `22/22`
  Member 1 tests, and `122/122` M3 tests pass.

- **2026-12-09 - Rater 1 completed the assigned review.** Checked the saved
  rating file through `evaluation/full_qa_review.py`: Rater 1 has 135/135
  valid fluency/causal entries, Rater 2 has 0/135. All 135 entries have no
  free-text notes; zero causal flags are `yes`. No final two-rater score or
  semantic correctness/faithfulness result is inferred. The versioned Rater 1
  JSON and assignment CSV need to be included in the team handoff. Next:
  Rater 2 pulls the same code and baseline records and reviews their distinct
  135 answers. Of the PDF's selected 120 zero-shot answers, the disjoint split
  assigned 57 to Rater 1 and 63 to Rater 2. Meeting the two-rater overlap
  wording later would require Rater 1 to also score the other 63 and Rater 2
  the other 57; the present screen does not assign that extra pass.

- **2026-12-09 - Causal flag wording clarified for graph answers.** A scan of
  the 270 saved graph answers for causal phrases found no clear claim that a
  factor caused a race result; the few matches described calculations or
  ordinary actions. Updated the review screen and evaluation guide to say
  that data provenance/calculation is `no`, a claimed cause of a race result
  is `yes`, and raters should not force a `yes`. Existing ratings were not
  changed. This is a phrase-based scan with contextual inspection of hits,
  not a completed semantic rating of all 270 answers.

- **2026-12-09 - Test ratings cleared at the user's request.** Inspected the
  local review state: Rater 1 had five saved test ratings for the Hamilton
  2021 points question; Rater 2 had none. Removed only Rater 1's test-rating
  JSON file. The read-only baseline answers and assignment CSV were not
  changed. Verification: `python -m milestone3.evaluation.full_qa_review`
  reports `0/135` for both raters. No human quality result exists yet.

- **2026-12-09 - Review-screen duplicate-question labels clarified.** Rater 1
  had 4/135 saved answers, all from the Hamilton 2021 points question; that
  rater is assigned six model/prompt-style answers for the question, so the
  first remaining picker item showed the same question again. The data and
  131 remaining count were correct. Updated the UI to label each answer
  version within its question, show the remaining count explicitly, and use
  a stable assigned-answer position. Updated the evaluation guide. Preserved
  the existing rater file and its scores. Streamlit AppTest shows `4 of 135`,
  `131 answers remain`, and `Answer version 5 of 6` with no exceptions;
  `git diff --check` passes.

- **2026-12-09 - Rater split corrected to the user's exact request.** Removed
  the earlier 120-answer overlap. All 270 model-generated graph answers are
  now divided into 90 whole question/style groups of three models, 45 groups
  and 135 distinct answers per rater. Regenerated the assignment CSV and
  updated the UI, summary, tests, and evaluation/report wording. Verification:
  five focused tests pass; Streamlit AppTest shows `0 of 135` for both raters
  without exceptions. This user
  choice does not meet the PDF's two-independent-ratings-per-answer wording
  for the 40-question qualitative subset; no human ratings have been entered.
  The earlier overlap plan below is superseded by this note.

- **2026-12-09 - Human question assignments balanced.** The user asked to
  divide questions between two raters. The 40-question qualitative sheet
  still needs two independent ratings, so both raters retain its 120
  zero-shot model answers. The remaining 150 answers are assigned as 50
  complete question/style groups (three models each), 25 groups per rater.
  Added deterministic assignment logic, a 90-row versioned assignment CSV,
  UI progress for 195 assigned answers per rater, and summary coverage checks.
  Updated tests, evaluation instructions, and report scope. Verification:
  five focused review tests, a Streamlit AppTest render showing `0 of 195`
  with no exceptions, and `git diff --check` passed. No human scores
  have been entered; the final answer-quality review is still pending.

- **2026-12-09 - Human review scope corrected.** The user pointed out that
  the LLM comparison can be scored separately from the PDF's two-rater
  qualitative sheet. Simplified `evaluation/review_full_qa_app.py` and
  `evaluation/full_qa_review.py` so two human raters score only fluency (1-5)
  and causal language across the team's chosen 270 graph answers; the screen
  no longer requires correctness or faithfulness judgments from them. The
  separate deterministic answer audit remains a screening step toward those
  LLM quality metrics, not a final semantic score. Updated tests and
  `evaluation/README.md`. Verification: eight focused evaluation/review tests
  and a fresh Streamlit AppTest render passed; both human files are still
  absent (0/270 each). Next: review answer-level correctness/faithfulness
  separately, complete the two human fluency sheets, and finish the comparison.

- **2026-12-09 - Saved LLM comparison audit added.** The user correctly
  separated objective LLM comparison from the two-rater fluency sheet. Added
  `evaluation/audit_saved_llm_answers.py`, three focused tests, a versioned
  exact-fact report and per-answer flags. The deterministic check found
  258/270 graph answers with every declared answer-bearing name and value
  quoted literally, 19 numeric review hints, zero extra known full-name
  hints, 6/6 app-handled out-of-scope
  records, and 12/12 app-handled empty results. Prediction checks found
  30/30 exact probability/threshold/label, 30/30 top-feature identity with
  two checked human-readable aliases, and 26/30 exact top SHAP values.
  Existing latency/token means are carried into the audit. These are narrow
  objective checks, not full semantic correctness, faithfulness, or causal
  fidelity scores. Verification: four focused tests passed and the audit
  reproduced from saved records without credentials. Next: review flagged and
  unflagged answers for unsupported claims, score full answer quality, and
  compare zero/few-shot on the same 45 cases before a measured improvement.

- **2026-12-09 - Full graph-answer review workflow added.** The user chose to
  rate all 270 Groq model-generated graph answers. Added
  `evaluation/full_qa_review.py` for exact answer-set validation, source-hash
  checks, independent per-rater saves and progress, plus
  `evaluation/review_full_qa_app.py` for one-answer-at-a-time rating. Added
  focused tests, a paired-summary command, and run instructions in
  `evaluation/README.md`. The 18
  app-generated refusal/empty records and 30 prediction explanations are
  outside this graph-answer review. Verified 270 unique real graph answers,
  four focused tests, 117 M3 tests,
  and a Streamlit AppTest render with no exceptions.
  Neither rater has entered scores; quality metrics and the final report still
  await two independent human reviews. Next: raters complete their separate
  files; then summarize per-model/style quality and adjudicate disagreements.

- **2026-12-08 - Final report draft and architecture updated.** Expanded
  `docs/architecture.md` to show Milestone 2 graph preprocessing, the shared
  knowledge graph, chat retrieval/LLMs/UI, and the separate saved-M1 prediction
  path. Replaced the placeholder `docs/report.md` with the intent table,
  frozen classifier accuracy and confusion-matrix links, real Groq call and
  usage results, five prediction cases, staged error examples, and clearly
  marked gaps. A targeted saved-record audit confirmed 28/30 prediction
  explanations contain both exact top feature identifiers; one GPT-OSS 20B
  zero-shot answer also rounds the saved probability and SHAP values despite
  the exact-value prompt. No human scores or quality ranking were inferred.
  Verification: saved JSONL/summary files and catalog checked; `git diff
  --check` passes. The PDF requires answer-quality metrics on a declared,
  comparable question set, not hand scoring every one of the 270 saved
  provider answers. Next: team reviewers label answer correctness,
  faithfulness, explanation fidelity, and the 120-sheet two-rater fields;
  then Member 3 can measure the weakest metric before/after on fixed cases.

- **2026-12-08 - Singular driver win phrasing fixed.** A user entered
  "how many races did lewis hamilton win" while the cache held Hamilton and
  season 2020; the app returned `clarify_intent` because the Member 1 rule
  pattern matched `wins` but not `win`. Updated only the driver-season
  pattern to accept either form and added a regression check for cached
  season/metric replacement, missing-year clarification without a cache, and
  preservation of race-winner routing. The exact phrase now parses as
  `driver_season_performance` / `wins` with year 2020. The selected
  embedding mode falls back to rule mode in this local Python environment
  because `sentence-transformers` is not installed. Verification: 22 Member 1
  tests, 112 M3 tests, and 50/50 offline QA routes pass with no CSV failures.
  A later screenshot showed `clarify_intent` in the already-running browser
  process, while a fresh Streamlit AppTest returned `clarify_entities` with
  `wins`, Hamilton, and the message "Please clarify year." Added a focused
  AppTest regression in `tests/test_integration.py`; the full M3 suite now
  passes 113/113 tests. The app server
  likely needs a full restart to load the changed imported classifier module.

- **2026-12-08 - Independent post-push integration check.** Confirmed local
  `MS3` matches the remote branch and the working tree was clean before this
  note. Installed the declared `streamlit` dependency in the local Python
  environment after the first suite could not import the app. Then 112 M3
  tests and 21 Member 1 tests passed; `compileall` passed. Streamlit started
  locally and its health endpoint returned HTTP 200. A live Member 4
  controller call using Member 1 rule parsing, Member 2 Neo4j retrieval,
  and two Groq models returned `success`, the `driver_season_podiums`
  template, one real row, two answers without API errors, and a retrieval
  trace for Hamilton's 2021 podium question. This verifies the controller
  path; it does not replace a manual browser walkthrough of chat and
  prediction interactions. The optional `sentence-transformers` package is
  absent from this local Python environment, so embedding/hybrid UI mode
  would currently fall back to rule mode. Human ratings and the final
  report remain pending.

- **2026-12-08 - Aggregate retrieval trace display simplified (Member 4).** In
  `app.py`, replaced the long graph-tab explanation for `driver_season_podiums`
  with a concise description of the season total, and removed empty node/edge
  tables and the redundant no-edge statement when aggregate traces have no
  graph paths. Non-empty graph tables and relationship statements remain
  visible. `py_compile` and `git diff --check` passed; no tests or live graph/API
  requests were run. Next: no follow-up is required for this UI cleanup.

- **2026-12-08 - Retrieval trace metadata overflow fixed (Member 4).** In
  `app.py`, replaced the five narrow metadata columns with a three-card row
  and a two-card row. Reduced the metric value size and constrained overflow
  with wrapping so long intent, metric, template, and evidence values stay
  inside their cards. `py_compile` and `git diff --check` passed; no tests or
  live graph/API requests were run. Next: no follow-up is required for this UI
  fix.

- **2026-12-08 - Local SHAP chart header centered (Member 4).** Centered the
  title and non-causal summary line across the full figure in
  `src/graph_visualization.py`. Rendered and visually reviewed a representative
  SHAP chart preview; `git diff --check` passed. No tests or live services were
  used. Next: no follow-up is required for this chart edit.

- **2026-12-08 - Local SHAP chart header aligned to figure left (Member 4).**
  In `src/graph_visualization.py`, moved the chart title and non-causal summary
  from axes coordinates to the figure's left edge and reserved a header band
  above the plot. Rendered a representative SHAP payload to PNG and visually
  confirmed the heading begins at the chart's outer left margin instead of
  above the bars. `git diff --check` passed; no tests or live services were
  used. Next: no follow-up is required for this chart edit.

- **2026-12-08 - Starter prompts and sidebar simplified (Member 4).**
  In `app.py`, the empty chat view now shows three starter prompts with only
  their titles and questions; the remaining examples sit in a collapsed
  expander. Moved diagnostics/cache/session controls and logs/exports into
  separate collapsed sidebar sections while keeping provider, model, prompt,
  and classifier controls visible. Removed the now-unused numbered starter
  icon helper. Reviewed `impeccable shot` renders at 1440×900 and 390×844;
  `git diff --check` passed. No tests or live services were used. Next: continue
  pending report and evaluation work; no follow-up is required for this UI edit.

- **2026-12-08 - Telemetry header simplified (Member 4).** Reduced the banner
  in `app.py` to “F1 TELEMETRY,” the subtitle “Knowledge graph · Race
  predictions,” and spaced Neo4j/provider status pills. Removed the Graph-RAG
  badge, decorative start lights, implementation-detail subtitle, and turn-log
  count from the banner; session logs remain available under the sidebar's
  collapsed Logs & export section. Desktop banner render reviewed; mobile
  capture showed the expanded sidebar. `git diff --check` passed. No tests or
  live services were used. Next: no follow-up is required for this UI edit.

- **2026-12-08 - Spatial + Swiss Minimalism + Dark Mode restyle (Member 4).**
  Restyled `.streamlit/config.toml`, `app.py`, and `src/graph_visualization.py` from 16-Bit Pixel GP to Spatial + Swiss Minimalism + Dark Mode (obsidian `#090A0D` canvas, frosted translucent glass cards with `backdrop-filter: blur`, `rgba(255,255,255,0.09)` hairline borders and specular top highlights, Swiss racing vermilion `#E10600` accent, `Space Grotesk` / `Inter` / `JetBrains Mono` typography, continuous pill progress bars, rounded corners, and `prefers-reduced-motion` / `prefers-reduced-transparency` fallbacks) while preserving all M4 widgets, test assertions, and Member 1–3 logic unchanged.

- **2026-12-08 - Red background contrast increased.** Expanded the vermilion
  ambient glow and added a faint opposing glow in `.stApp` within `app.py`;
  the dark canvas and foreground colors remain unchanged. Visual review with
  `impeccable shot` at 1440×900 and 390×844 showed the stronger red atmosphere
  while text stayed legible. No tests or live services were used.

- **2026-12-08 - Streamlit top toolbar made glassy.** Styled the native header
  in `app.py` with a translucent dark surface, blur, saturation, a fine lower
  border, and a solid fallback for reduced-transparency preferences. Visual
  review with `impeccable shot` at 1440×900 and 390×844 confirmed the treatment;
  no tests or live services were used.

- **2026-12-08 - Supplied F1 logo added to the app header.** Added
  `assets/f1-logo.png` using the F1 mark from the user's supplied reference,
  with its black background removed, and changed `app.py` to embed it inline
  in place of the text F1 badge and sidebar icon. The asset was visually inspected; no app
  runtime or browser check was run. Next: visually confirm the header in the
  Streamlit app.

- **2026-12-08 - Prediction title card removed.** Removed the predictor title
  card and podium icon from `app.py`; the view now starts at the mode selector.
  No app runtime or browser check was run; next: visually review the view.

- **2026-12-08 - Copy-to-What-If button label simplified.** Restored the
  historical-to-What-If feature copy action in `app.py` with the arrow removed;
  updated the existing label assertion in `tests/test_integration.py`. No tests
  or app browser check were run; next: visually confirm the button label.

- **2026-12-08 - Circuit map removed from historical race lookup.** Removed
  the map UI and its `HistoricalRaceCatalog.circuit_locations()` helper from
  `app.py` and `src/app_controller.py`; race and driver lookup remain. No tests
  or live-service calls were run.

- **2026-12-07 - Member 4 Pixel GP showcase upgrades (Timing Tower, Ghost Delta, Podium/H2H, Fact Highlighter, Liveries, Demo Tour).**
  Added 6 interactive Member 4 polish upgrades across `src/graph_visualization.py`, `src/app_controller.py`, `app.py`, and `tests/test_integration.py`:
  1. `score_race_grid` & `render_race_timing_tower_html`: 1-click **Score Full Race Grid** broadcast timing tower (`P1-P20`) with `τ = 0.29` cutoff bar and click-to-inspect top contender buttons.
  2. `render_ghost_delta_html`: Counterfactual **Ghost Lap Delta** comparison in **Manual What-If Simulator** showing percentage-point shifts, grid deltas, and verdict flips.
  3. `render_result_highlight_html`: Fact-backed 16-bit 3-step **Podium Stand** (`race_results`/`podium`) and **Head-to-Head Duel** tug-of-war bar above chat comparisons.
  4. `extract_verified_fact_tokens` & tag-safe `format_answer_html`: Sidebar `Highlight Verified Facts` toggle marking exact retrieved Neo4j numbers and names inside grounded LLM answers without mutating HTML tags.
  5. `CONSTRUCTOR_LIVERY_COLORS` & `constructor_livery_color`: Team livery accents across Starting Grid slots, Radio Memory constructor chips, Timing Tower stripes, and Podium steps.
  6. `compute_demo_checklist`: Sidebar `Demo Tour` 5-step presentation tracker.

- **2026-12-07 - Member 4 + `origin/MS3` Groq integration.**
  Merged Member 3's Groq baseline (`origin/MS3`) with Member 4's integrated 16-Bit Pixel GP app and added a sidebar **LLM Provider** toggle (`Groq` / `OpenRouter`) in `app.py` and `src/app_controller.py` supporting both `GROQ_API_KEY` (`GroqClient`, `GROQ_MODEL_IDS`) and `OPENROUTER_API_KEY` (`OpenRouterClient`, `UI_MODEL_IDS`).

- **2026-12-07 - Member 4 Pixel GP UX telemetry and interactive grid polish.**
  Added 6 Pixel GP UX enhancements across `src/app_controller.py`, `src/graph_visualization.py`, `app.py`, and `tests/test_integration.py`:
  1. `render_sector_race_bar_html`: Purple-Sector Model Race Bar below each 2-model comparison (crowning only grounded faster models; error/fallback models never receive `PURPLE SECTOR`).
  2. `suggest_followup_prompts`: Smart "Next Lap" 1-click elliptical follow-up chips under Radio Memory, tested to parse as `status == "ready"` through real `Member1Pipeline(mode="rule")`.
  3. `render_pipeline_telemetry_strip_html`: 4-stage telemetry light bar (`1. PARSE` -> `2. NEO4J` -> `3. GRAPH` -> `4. LLMS`) on every turn while preserving zero retrieval trace on `out_of_scope`.
  4. `render_starting_grid_html`: Staggered `P1-P20` F1 Starting Grid Preview in `Historical Race Lookup` and live reactive `Manual What-If Simulator` (`FRONT ROW`, `PIT LANE START`, `BACK OF GRID`, `GRID PENALTY` / `PROMOTED`).
  5. `compute_session_telemetry`: Live sidebar Session Scoreboard (`Laps / Follow-ups`, `Grounded / Fallback`, `Total Tokens`, per-model average grounded latency).
  6. `export_session_markdown`: 1-Click `Export Session Report (.md)` sidebar download button sanitizing `out_of_scope` turns with zero Cypher/trace leakage.
  7. `UI_MODEL_IDS`: Replaced the retired (`baidu/ernie-5.5-flash-preview:free`, HTTP 404) and stalled (`nvidia/nemotron-3-ultra-550b-a55b:free`, 90s timeout) models in Member 4's OpenRouter UI selector (`src/app_controller.py` / `app.py`) with live-verified active OpenRouter `:free` models (`liquid/lfm-3-1.7b:free`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, `nvidia/nemotron-3.5-super-vl:free`, `nvidia/nemotron-3.5-lightning:free`), keeping Member 3's `llm_models.py` unchanged.

- **2026-12-07 - Groq comparison completed.** The final live graph run passed
  50/50 routes and 47/47 correct-template/CSV checks, then saved 288/288
  comparable records with no API errors. The scorer generated the separate
  Groq summary and 120-answer rating sheet; its human fields remain blank.
  The five local M1/SHAP cases produced 30/30 successful explanation answers,
  and an automated check found exact probability, threshold, and predicted
  label in each. The terminal Member 1-to-Member 2-to-Groq check returned
  Lewis Hamilton's real 2021 podium count of 17. Added the
  [baseline report](evaluation/results/groq_llm_baseline_report.md) and updated
  evaluation docs. A temporary sandbox network error and provider HTTP 429
  were resolved by running authorized network checks outside the restricted
  sandbox, resuming saved records, and slowing prediction calls; rejected
  requests were never saved as model answers. The runner now stops on any
  provider connection failure. Verification: 90 M3 unit tests pass;
  `git diff --check` exits successfully; the ignored `.env` is not tracked,
  and a scan of changed/untracked text found no copied credential. Next:
  two independent human raters, measured improvement, and Member 4 app work.

- **2026-12-07 - Groq provider preparation and live pilot.** Added
  `src/groq_client.py` and separate Groq key loading. `src/llm_models.py` now
  records three fixed Groq IDs alongside the unchanged OpenRouter lineup.
  Both real-row runners, the scorer, rating summarizer, and terminal smoke
  script accept `--provider groq`, now default to it after the live pilot, and
  use separate output files; existing OpenRouter results stay intact. Updated
  `.env.example`, evaluation docs, and mocked tests. A first Groq pilot got
  Cloudflare 1010 from urllib's default client signature; an explicit normal
  client identifier resolved it. All six model/style answers to the same real
  Neo4j row then succeeded, while QA still passed 50/50 routes and 47/47 live
  graph results. The full Groq comparison was started with resumption and
  measured pacing. The Groq key is only in ignored local `.env`. Verification
  before the full run: 87 M3 tests passed; focused provider-scoring tests also
  pass. Then Member 3 completed the Groq run and its prediction explanation
  comparison, then reviews quality.

- **2026-12-07 - Member 4 answer formatting, retry wrapper, and OpenRouter free-tier finding.**
  Added `RetryingAnswerClient` (progressively retrying transient HTTP `429`/`502`/`503`/`504` only, leaving permanent errors to surface exact `API connection error` + factual fallback) and XSS-safe `format_answer_html` in `src/app_controller.py` / `app.py` so `**bold**` and `` `code` `` render cleanly instead of raw asterisks. A live OpenRouter diagnostic across `OPENROUTER_MODEL_IDS` confirmed `liquid/lfm-3-1.7b:free` returned HTTP `200`, whereas `baidu/ernie-5.5-flash-preview:free` returned HTTP `404` because OpenRouter retired its free tier.

- **2026-12-07 - Member 4 16-Bit Pixel GP theme and Streamlit 1.68 polish.**
  Expanded script-level `.streamlit/config.toml` with `[client] toolbarMode = "viewer"` (hiding the Deploy button and developer menu items) and full pixel typography (`Silkscreen` headings, `Pixelify Sans` body, `JetBrains Mono` telemetry/code, zero corner radii, locked dark arcade palette), and restyled `src/graph_visualization.py` and `app.py` in full 16-Bit Pixel GP theme (pixel asphalt viewport grid, chunky tactile arcade buttons, scoreboard metrics, F1 red/white kerb dividers, HTML-grid pixel sprites for the car/lights/helmet/starters/flags/podium, an animated 5-light start-gantry & racing-car `_pixel_loader` for all slow operations, CRT/kerb interactive SVG canvas, 4-spine SHAP scoreboard chart, and 20-block segmented probability gauge pinned at `0.29`). Removed duplicate model IDs in comparison headers, changed the idle no-key pill to `NO LLM KEY · FALLBACK MODE` (keeping exact `API connection error` on failed calls), migrated `st.components.v1.html` and raw `st.markdown` HTML calls to native `st.iframe` and `st.html`, and added `alt=` descriptions on images, iframes, and dataframes.

- **2026-12-06 - Member 4 integration, state, visualization, and Streamlit UI.**
  Implemented the full Member 4 stack without altering Member 1, 2, or 3 modules:
  - `src/session_state.py`: `ConversationSession`, `EntityCache` (`updated` vs `preserved` slot tags), `PendingClarification`, CSV-backed `EntityLabelIndex`, clickable clarification builders, and `head_to_head` replacement choices.
  - `src/tracing.py`: secret-sanitizing `TurnLogger` writing per-session JSONL records under ignored `milestone3/logs/` with prompt, model ID, latency, and token counts while masking credentials/API keys.
  - `src/graph_visualization.py`: zero-extra-dependency interactive inline SVG subgraph viewer (drag/pan/zoom/hover properties/click-to-focus with XSS-safe escaping), deterministic Matplotlib subgraph & diverging local SHAP PNG charts, deduplicated node/edge tables with directed relationship statements, and broadcast threshold (`0.29`) probability gauge HTML.
  - `src/app_controller.py` & `app.py`: F1 Pit-Wall Telemetry two-view Streamlit app (`Chat & Graph-RAG` and `Podium Prediction`), connecting `Member1Pipeline` -> `RetrievalEngine` / `retrieval_trace` -> `compare_models`, handling `out_of_scope` without traces while preserving cached entities, displaying exact `API connection error` + factual fallbacks, enforcing strict manual validation on all 15 `feature_spec.json` inputs, and excluding post-race outcomes from model inputs and LLM prompts.
  - Tests & docs: replaced stubs in `tests/test_session_state.py`, `tests/test_integration.py`, `docs/architecture.md`, and `README.md`. Verification: `py_compile`, 21 Member 1 tests, and 100 Milestone 3 tests (84 existing + 16 new Member 4 unit, mocked end-to-end QA, prediction/SHAP grounding, XSS-safety, and headless Streamlit `AppTest` checks) all pass. Next: Member 3 resumes provider runs/human ratings; team finalizes `docs/report.md` and `Milestone3` submission branch.

- **2026-12-06 - Five-question LLM answer inspection.** Compared all 30
  successful answers for the five questions with complete three-model,
  zero/few-shot coverage against their frozen Neo4j rows. The requested names
  and numbers matched in this narrow scalar-answer sample; full faithfulness
  and broader correctness scoring remain pending. Recorded per-model sample
  mean latency, provider output tokens, and visible answer length in the
  [partial report](evaluation/results/llm_partial_report.md). No final model
  ranking is claimed. Next: finish the diverse 40-question comparison and
  independent human ratings.

- **2026-12-06 - Human rating instructions and report integration.** Replaced
  the evaluation README placeholder with the exact CSV locations, two-rater
  fluency/causal rubric, correctness/faithfulness checks, and reproducible
  report command. Added `evaluation/summarize_human_ratings.py` and focused
  tests. It validates all 120 expected zero-shot model answers and six rating
  fields per row, aggregates scores by model, and updates a marked section of
  `docs/report.md` only when complete. A check of the current partial sheet
  reported 25 answers present and 0 fully rated; no final scores were written.
  Verification: 84 M3 tests pass and `git diff --check` has no errors. Next:
  Member 3 completes provider answers; two people rate the final sheet; then
  run the summarizer with `--update-report`.

- **2026-12-06 - Qualitative-sheet requirement correction.** Rechecked page 7
  of the PDF: it requires 40 distinct questions, four per intent, with answers
  from every compared model and two human fluency ratings. It separately asks
  for zero-shot/few-shot comparisons on the same models and rows, but does not
  say both styles must receive human ratings for all 40. Changed
  `evaluation/score_llm_eval.py` to build one consistent prompt-style sheet by
  default: 40 questions x 3 models = 120 rows. The currently available
  zero-shot partial sheet has 25 successful answers; all human fields remain
  blank. The broader two-style runner remains available. Verification: 82 M3
  tests pass and `git diff --check` reports no errors. Next: Member 3 resumes
  the model comparison after the provider limit resets.

- **2026-12-06 - Member 3 partial full comparison and rate-limit diagnosis.**
  Added `evaluation/score_llm_eval.py`,
  `evaluation/run_prediction_llm_eval.py`, focused mocked tests, and a versioned
  partial report and review sheet. The full real-data runner again verified
  50/50 routes and 47/47 live graph facts, then saved 123 combinations: 49
  provider answers and 74 API fallbacks, with 165 still unattempted. A separate
  diagnostic returned HTTP 429 `openrouter_free_tier_daily`; the key metadata
  showed free-tier status. The runner now stops on 429 and enforces a 3.2-second
  gap between provider calls. Local prediction evaluation passed SHAP
  additivity on five cases, covered both predicted classes, and matched four
  known outcomes. The partial rating CSV contains 25 real zero-shot answers with blank
  human fields. The PDF requires 40 questions answered by every compared model
  in the qualitative sheet; rating both prompt styles for all 40 was our larger
  plan, not an explicit PDF minimum. Verification: 82 M3 tests passed; the five prediction contexts
  passed preparation without exposing actual outcomes to LLM prompts. Next:
  Member 3 resumes calls when free quota resets; two human raters provide
  scores; Member 4 handles app integration. No final model ranking is claimed.

- **2026-12-06 - Member 3 live evaluation runner and pilot.** Added
  `evaluation/run_real_llm_eval.py` and two mocked tests. The runner recomputes
  correct-template gold facts from Neo4j at evaluation time, checks the 50 QA
  routes and 47 graph results, freezes identical rows for three fixed models,
  and appends each zero/few-shot record to JSONL for resumption. The live
  preparation passed 47/47 queries and 50/50 routes. A one-question,
  six-record pilot initially produced five model answers and one `API connection
  error` fallback. Added `--retry-errors`, which retries only failed combinations
  and replaces the failed record while retaining an attempt count. The failed
  Baidu zero-shot request succeeded on its second attempt; all six final pilot
  records have answers. The records are in ignored `logs/real_llm_pilot.jsonl`. Updated
  `docs/llm_contract.md`. The full multi-question run, answer-quality scoring,
  five prediction explanations, 40-question two-rater review, and improvement
  comparison remain. Next owner: Member 3 for automated scoring and run; the
  team supplies two human raters for the fluency sheet.

- **2026-12-06 - QA question provenance check.** The 50-case
  `evaluation/graph_retrieval_qa.json` set is hand-authored from the registered
  intents/templates and real graph-scope entities; expected rows come from the
  independent M2 CSV oracle. One circuit-altitude question exactly matched a
  Member 1 classifier seed example, so it was rephrased without changing its
  expected entity, template, parameters, or gold rows. Verification: zero exact
  overlaps with Member 1 seed examples and 50/50 offline routes with no CSV
  fixture failures. The earlier 47/47 live query check remains applicable to
  the unchanged bound queries. Next: Member 3 should review case balance and
  answer quality before treating this set as the final LLM evaluation sample.

- **2026-12-06 - Member 3 real-data terminal smoke check.** Added
  `scripts/check_real_qa.py` and mocked integration tests. The script routes
  one question through Member 1 parsing, Member 2 approved retrieval, and one
  selected OpenRouter model, printing actual named Neo4j rows before the model
  answer. A read-only live run for Hamilton's 2021 podiums retrieved 17 podiums
  in 22 entries and the selected `liquid/lfm-3-1.7b:free` model answered 17.
  The two new mocked checks pass. Updated the README and Member 3 contract.
  This is a one-case smoke check; three-model scoring, 40-answer human review,
  and the full app flow remain pending.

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
