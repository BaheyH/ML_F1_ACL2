# Milestone 3 report

**Status (2026-12-08):** The integrated app, retrieval QA set, saved-model
prediction cases, and three-model Groq baseline are implemented. Human
ratings, final answer-quality scores, and the measured before/after result
remain pending. Unrated answers are not reported as correct.

## System architecture

The [architecture diagram](architecture.md#end-to-end-pipeline) shows the
earlier Milestone 2 preprocessing and immutable Neo4j graph, question
classification, parameterized retrieval, grounded LLM comparison, and
Streamlit interface. The prediction path computes strictly pre-race features
from versioned Milestone 1 history and loads the saved LightGBM model without
retraining. Both paths may read the same graph. Prediction graph context is
bounded to races before the target date; the LLM never selects Cypher.

## Question types and examples

The [intent catalog](intent_catalog.md) records all required entity slots,
example phrasings, named templates, output columns, and result meanings.
There are ten graph intents plus `out_of_scope` and `podium_prediction`:

| Intent | Required entities | Example | Result |
| --- | --- | --- | --- |
| `driver_season_performance` | Driver, year | Hamilton's 2021 podiums? | `driver_season_podiums`: season count. |
| `driver_circuit_performance` | Driver, circuit | Hamilton's wins at Monza? | `driver_circuit_wins`: circuit count. |
| `constructor_performance` | Constructor | Ferrari's 2021 points? | `constructor_points`: season total. |
| `head_to_head` | Two drivers | Hamilton versus Bottas in 2021? | `head_to_head_race_finishes`: shared-race comparison. |
| `race_results` | Race | Who won the 2019 German GP? | `race_winner`: winner row. |
| `circuit_facts` | Circuit | Where is Monza? | `circuit_location`: circuit location. |
| `qualifying_performance` | Race | Who qualified first at the 2019 German GP? | `qualifying_pole`: pole sitter. |
| `grid_position_gains` | Race, sometimes driver | Hamilton's grid change in the 2019 German GP? | `grid_driver_gain`: position change. |
| `pit_stops_strategy` | Race, sometimes driver | Hamilton's stop count in the 2019 German GP? | `pit_driver_count`: stop count. |
| `season_and_history` | Year or range | How many drivers raced in 2021? | `season_driver_count`: distinct drivers. |
| `out_of_scope` | None | What was yesterday's weather? | Fixed refusal, no Cypher or LLM call. |
| `podium_prediction` | Prediction inputs or driver and race | Predict a historical podium. | Saved M1 model, not graph QA. |

## Intent comparison and entity handling

The [Member 1 evaluation](../member1/EVALUATION_RESULTS.md) used the same
60 final questions for all classifiers. These results measure the frozen
versions before a later singular-`win` phrasing fix, not the updated rule
classifier. The final set must not be reused for tuning.

| Classifier | Development (72) | Final (60) | Final confusion matrix |
| --- | ---: | ---: | --- |
| Rule | 72/72 (100.0%) | 24/60 (40.0%) | [Matrix](../member1/results/rule_final_confusion_matrix.png) |
| BGE embedding | 57/72 (79.2%) | 36/60 (60.0%) | [Matrix](../member1/results/embedding_final_confusion_matrix.png) |
| Hybrid | 71/72 (98.6%) | 43/60 (71.7%) | [Matrix](../member1/results/hybrid_final_confusion_matrix.png) |

The Streamlit app defaults to **rule** mode and offers embedding and hybrid
as choices. If `sentence-transformers` is missing, those choices visibly
fall back to rule. The final rule test had 33 `uncertain` predictions among
36 errors. Ambiguous driver names such as `Schumacher` trigger clarification
instead of a guess. Follow-ups retain resolved slots until replaced.

## Retrieval and LLM baseline

The [50-case QA set](../evaluation/graph_retrieval_qa.json) covers graph
intents, ambiguity, follow-ups, out-of-scope questions, and empty results.
Offline routing passed 50/50 and 47 graph cases passed live Neo4j plus
independent CSV checks. Three Groq models received identical real rows under
zero-shot and few-shot prompts. The [records](../evaluation/results/groq_llm_records.jsonl)
contain 270 successful provider answers (45 questions x 3 models x 2 styles)
and 18 app-handled records. The 6/6 out-of-scope refusals and 12/12 empty
responses measure application policy; no LLM was called for them.

| Groq model | Style | Calls | Mean API latency (s) | Mean input tokens | Mean output tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-120b` | Zero-shot | 45 | 1.018 | 425.8 | 240.9 |
| `openai/gpt-oss-120b` | Few-shot | 45 | 1.107 | 521.8 | 260.9 |
| `openai/gpt-oss-20b` | Zero-shot | 45 | 0.839 | 425.8 | 262.0 |
| `openai/gpt-oss-20b` | Few-shot | 45 | 0.810 | 521.8 | 277.7 |
| `qwen/qwen3.8-27b` | Zero-shot | 45 | 0.887 | 400.5 | 116.3 |
| `qwen/qwen3.8-27b` | Few-shot | 45 | 0.706 | 502.5 | 94.4 |

These are usage measurements, not quality rankings. The [automated
summary](../evaluation/results/groq_llm_auto_summary.json) has 19 numeric
review hints, including false positives; they are not correctness or
faithfulness scores. Those metrics and the zero/few quality comparison need
a declared, consistent set of question cases scored against the retrieved
rows for every compared model and prompt style. The PDF does not require
individual hand scoring of all 270 saved provider answers. The earlier OpenRouter
[pilot](../evaluation/results/llm_partial_report.md) used different models
and is not mixed with this comparison.

A separate [exact-fact audit](../evaluation/results/groq_llm_exact_fact_audit.json)
checks answer-bearing names and numbers from the correct template rows across
**all 270** graph answers. **258/270** repeat every required fact literally;
the [flag sheet](../evaluation/results/groq_llm_exact_fact_flags.csv) identifies
the other 12, 19 numeric review hints, and zero extra *known full entity-name*
hints. This is a reproducible screening
metric, **not** a semantic correctness or faithfulness score: a response can
repeat the right values while adding an unsupported claim, or express a fact
correctly without the exact spelling required by this check.

| Groq model | Zero-shot exact-fact coverage | Few-shot exact-fact coverage |
| --- | ---: | ---: |
| `openai/gpt-oss-120b` | 45/45 | 44/45 |
| `openai/gpt-oss-20b` | 41/45 | 38/45 |
| `qwen/qwen3.8-27b` | 45/45 | 45/45 |

## Prediction explanation cases

The [five M1 cases](../evaluation/results/prediction_local_cases.json) include
three predicted podiums and two predicted non-podiums. All five local SHAP
explanations passed additivity checks; four predicted labels matched known
outcomes. The [Groq records](../evaluation/results/groq_prediction_explanations.jsonl)
contain 30/30 model answers. All 30 include the exact saved probability,
threshold, and label by a text check. That check does not establish full
explanation fidelity: 28/30 answers spell out both top feature identifiers
exactly, while two GPT-OSS 20B answers use human-readable feature names that
were checked against the same top positive and negative features. Thus top
feature *identity* is present in 30/30; both top SHAP values appear literally
in 26/30. Signs, interpretation, rounded extra values, and causal wording
still require review.
Actual post-race outcomes are excluded from the LLM prompts.

## Error analysis by stage

| Stage | Evidence | Meaning or next check |
| --- | --- | --- |
| Intent | Rule mode had 33 uncertain predictions among 36 errors on the frozen 60-question set. A later singular-`win` question also initially failed. | Unusual phrasings are a major weakness. The `win` pattern was fixed, but a new independent set is needed to measure the update. |
| Entity | `Schumacher` alone triggers clarification in QA. | Deliberate refusal to guess, not a verified entity error. |
| Query | 47/47 live graph checks passed; two QA items had valid empty results. | No query failure was observed. Empty data must stay empty. |
| Model row reading | GPT-OSS 20B wrote `26`, `18`, `15` points for a German GP podium row containing `26.0`, `18.0`, `15.0`. | Numerically equal but different displayed precision; inspect all flagged cases. |
| Prediction explanation | For case `prediction_579_803`, GPT-OSS 20B zero-shot included the exact probability `0.6077558314821375` but also rounded it to `0.61` and `60.8%`, and shortened local SHAP values. | Confirmed breach of the exact-value prompt rule; review the feature descriptions and causal wording before scoring explanation fidelity. |
| Hallucination | Automated numeric hints include false positives; human labels are absent. | No hallucination rate is claimed yet. |

## Human ratings, measured improvement, and limitations

The [two-rater sheet](../evaluation/results/groq_llm_human_ratings.csv) holds
120 zero-shot answers from 40 distinct questions (four per graph intent,
three models per question). **Zero of 120 rows are fully rated.** Two people
must independently score fluency (1-5) and causal language; correctness and
faithfulness need checked labels too. The PDF does not require two human
ratings for all 270 provider outputs. Once complete, run
`python -m milestone3.evaluation.summarize_human_ratings --provider groq --update-report`.
The team has chosen to review all 270 graph answers as an expanded evaluation.
The [local review screen](../evaluation/README.md#full-270-answer-graph-review)
divides the 270 answers into two disjoint sets of 135, keeping all three
models for a question/prompt style together. Correctness and faithfulness are
assessed outside that human sheet. This assignment does not supply two
independent ratings per answer for the PDF's 40-question qualitative subset.
Both raters have now completed their disjoint 135-answer fluency/causal
assignments (**270/270** total; Rater 1 mean fluency `4.14`, Rater 2 mean
fluency `3.92`, **0/270** causal flags), summarized in
[`groq_full_qa_human_summary.json`](../evaluation/results/groq_full_qa_human_summary.json):

| Model | Style | Answers | Rater 1 Mean | Rater 2 Mean | Combined Mean | Causal Flags |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-120b` | `zero_shot` | 45 | 3.95 | 3.96 | 3.96 | 0 |
| `openai/gpt-oss-120b` | `few_shot` | 45 | 4.13 | 3.95 | 4.04 | 0 |
| `openai/gpt-oss-20b` | `zero_shot` | 45 | 4.52 | 3.96 | 4.22 | 0 |
| `openai/gpt-oss-20b` | `few_shot` | 45 | 4.29 | 3.95 | 4.13 | 0 |
| `qwen/qwen3.8-27b` | `zero_shot` | 45 | 4.00 | 3.71 | 3.84 | 0 |
| `qwen/qwen3.8-27b` | `few_shot` | 45 | 3.96 | 4.00 | 3.98 | 0 |

Because the two 135-answer assignments do not overlap, this table does not
report between-rater agreement and does not establish semantic correctness,
faithfulness, or prediction explanation fidelity.

One measured before/after improvement is still required. The first-run
quality scores are missing, so the weakest metric cannot be selected
honestly yet. After scoring, change one prompt or classification behavior,
rerun a fixed set of the **same** cases, rows, and models, then report both
measurements and the subset size. Existing improvements include singular
`win` recognition and app-level fallback handling; at least one fix must be
linked to measured evidence in the final version.

Current limitations include weak rule-classifier generalization, bounded
graph coverage, provider rate limits, and unverified answer quality until
human review. SHAP describes model reliance, not a causal guarantee. A full
manual browser walkthrough and fresh-setup check remain before submission.

<!-- BEGIN LLM HUMAN RATINGS -->
Human ratings pending; no final qualitative scores are claimed.
<!-- END LLM HUMAN RATINGS -->
