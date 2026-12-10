# Milestone 3 report

**Status (2026-12-10):** The integrated app, retrieval QA set, saved-model
prediction cases, and three-model Groq baseline are implemented. Both raters
finished their assigned fluency and causal-language reviews of all 270 graph
answers. The 270 graph answers now have separate correctness and faithfulness
labels, the 30 prediction explanations have a defined top-feature fidelity
score, and the saved zero/few-shot runs provide a paired before/after result.
The manual app walkthrough and fresh-setup check remain outside this report's
verified evidence.

## System architecture

![Formula 1 Graph-RAG and podium prediction system architecture](architecture_system.png)

The diagram above and its [Mermaid source](architecture.md#end-to-end-pipeline) show the
earlier Milestone 2 preprocessing and immutable Neo4j graph, question
classification, parameterized retrieval, grounded LLM comparison, and
Streamlit interface. The prediction path computes strictly pre-race features
from versioned Milestone 1 history and loads the saved LightGBM model without
retraining. Both paths may read the same graph. Prediction graph context is
bounded to races before the target date; the LLM never selects Cypher.
An empty graph result is known only after retrieval and goes directly to the
chat interface without an LLM call.

## Question types and examples

The [intent catalog](intent_catalog.md) records all required entity slots,
example phrasings, named templates, output columns, and result meanings.
The graph examples below use questions and template results from the
[verified QA set](../evaluation/graph_retrieval_qa.json), rather than illustrative
counts. There are ten graph intents plus `out_of_scope` and
`podium_prediction`:

| Intent | Required entities | Example question | Matching template result |
| --- | --- | --- | --- |
| `driver_season_performance` | Driver, year | How many podiums did Lewis Hamilton get in 2021? | `driver_season_podiums`: **17** podiums. |
| `driver_circuit_performance` | Driver, circuit | How many wins did Lewis Hamilton have at Monza? | `driver_circuit_wins`: **5** wins. |
| `constructor_performance` | Constructor, year | How many points did Ferrari score in 2021? | `constructor_points`: **322.5** points. |
| `head_to_head` | Two drivers, year | Compare Lewis Hamilton versus Valtteri Bottas in 2021. | `head_to_head_race_finishes`: **22** shared races; Hamilton ahead **18**, Bottas **4**, ties **0**. |
| `race_results` | Race name, year | Who won the 2019 German Grand Prix? | `race_winner`: **Max Verstappen**. |
| `circuit_facts` | Circuit | Where is the 2019 German Grand Prix circuit located? | `circuit_location`: **Hockenheimring**, Hockenheim, Germany. |
| `qualifying_performance` | Race name, year | Who qualified first at the 2019 German Grand Prix? | `qualifying_pole`: **Lewis Hamilton**. |
| `grid_position_gains` | Race, driver | How many positions did Lewis Hamilton gain from the grid at the 2019 German Grand Prix? | `grid_driver_gain`: grid **1**, finish **9**, change **-8** (lost eight places). |
| `pit_stops_strategy` | Race, driver | How many pit stops did Lewis Hamilton make at the 2019 German Grand Prix? | `pit_driver_count`: **6** stops. |
| `season_and_history` | Year | How many drivers raced in the 2021 season? | `season_driver_count`: **21** drivers. |
| `out_of_scope` | None | What was yesterday's weather? | No graph template; app-level refusal without retrieval. |
| `podium_prediction` | Prediction inputs or driver and race | Predict a historical podium. | No graph QA template; saved M1 model returns probability and class. |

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

The deployed Streamlit default is **rule** mode; embedding and hybrid are
selectable alternatives. This is an operational choice: the rule classifier
starts from local patterns without initializing the BGE encoder. Selecting
embedding or hybrid constructs `SentenceTransformer('BAAI/bge-small-en-v1.5')`;
if that model cannot load, the app visibly falls back to rule mode. The
default is therefore usable when neural inference is unavailable. This is
**not** a quality advantage: on the frozen 60-question set, hybrid scored
**43/60**, embedding **36/60**, and rule **24/60**. Hybrid is the stronger
measured option when its encoder is available. The later singular-`win` fix
has no new independent final-set score, so the table must not be read as a
measurement of the current revised rule classifier. The final rule test had
33 `uncertain` predictions among 36 errors. Ambiguous driver names such as
`Schumacher` trigger clarification instead of a guess. Follow-ups retain
resolved slots until replaced.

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

These are usage measurements, not quality rankings. All **270 saved
model-generated graph answers** were reviewed against their frozen question,
retrieved rows, and data scope. The [answer-level labels](../evaluation/results/groq_llm_quality_labels.csv)
and [summary](../evaluation/results/groq_llm_quality_summary.json) use two
binary rules: **correctness** requires the requested names, values, and list
coverage to match the rows; **faithfulness** requires every substantive claim
to be supported by the rows or scope. Numerically equivalent wording, such as
"one" for `1`, counts as correct; literal decimal spelling is audited
separately below. This is a single agent's row-level review aided by the
deterministic flags, not a second human rating. Each label is tied to the
exact saved answer by a SHA-256 hash, and every `no` has an evidence note.

| Groq model | Style | Correct / 45 | Faithful / 45 |
| --- | --- | ---: | ---: |
| `openai/gpt-oss-120b` | Zero-shot | 45 | 44 |
| `openai/gpt-oss-120b` | Few-shot | 45 | 45 |
| `openai/gpt-oss-20b` | Zero-shot | 44 | 42 |
| `openai/gpt-oss-20b` | Few-shot | 43 | 42 |
| `qwen/qwen3.8-27b` | Zero-shot | 44 | 42 |
| `qwen/qwen3.8-27b` | Few-shot | 45 | 45 |
| **All** | **Both** | **266/270 (98.5%)** | **260/270 (96.3%)** |

The earlier OpenRouter [pilot](../evaluation/results/llm_partial_report.md)
used different models and is not mixed with this comparison. The [automated
summary](../evaluation/results/groq_llm_auto_summary.json) has 19 numeric
review hints, including false positives; these were review aids, not scores.

A separate [exact-fact audit](../evaluation/results/groq_llm_exact_fact_audit.json)
checks answer-bearing names and numbers from the correct template rows across
**all 270** graph answers. **258/270** repeat every required fact literally;
the [flag sheet](../evaluation/results/groq_llm_exact_fact_flags.csv) identifies
the other 12, 19 numeric review hints, and zero extra *known full entity-name*
hints. This is a separate exact-quote screening metric. It is lower than the
reviewed correctness count because, for example, "one" answers a `1` count
correctly, and a list of Q1 times can omit a driver with a null Q1 value. It
does not replace the correctness or faithfulness judgments above: its known
name list missed Qwen's invented `Simone (Toto)` aside.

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
contain 30/30 model answers. The [fidelity review](../evaluation/results/groq_prediction_fidelity_summary.json)
uses the milestone's specific feature criterion: the explanation names the
strongest positive and negative **local** SHAP contributors with the correct
direction. All **30/30** meet it, including two GPT-OSS 20B answers that use
checked human-readable feature aliases. All 30 include the exact probability,
threshold, and predicted label; **26/30** quote both top SHAP values exactly.
The other four and several answers with rounded extra values breach the
prompt's exact-value rule without changing which features were most important.
For example, GPT-OSS 120B zero-shot incorrectly says three named positive
features sum to more than `3.3` log-odds units; their values sum to about
`3.285`. GPT-OSS 120B few-shot for another case compares a log-odds score
directly with the `0.29` probability threshold in prose. These interpretation
errors are recorded separately from the narrower top-feature metric. No
answer was found claiming that a feature *caused* the real race outcome.
Actual post-race outcomes are excluded from the LLM prompts.

The five [saved prediction cases](../evaluation/results/prediction_local_cases.json)
are shown below. All use the saved **0.29** classification threshold. Displayed
probabilities and contributions are rounded to six decimals; the linked
artifact retains their original values. SHAP contributions are on the
positive-class **raw-score (log-odds)** scale, not changes in probability.

| Case, driver and race | Podium probability | Predicted class | Actual finish | Top positive local SHAP | Top negative local SHAP |
| --- | ---: | --- | ---: | --- | --- |
| `prediction_642_833` — Nino Farina, 1950 British GP | 0.377127 | Podium | 1st | `qual_position_imputed` +1.492863 | `constructor_form_podiums_last10` -0.419494 |
| `prediction_744_821` — Ken Downing, 1952 British GP | 0.173951 | Non-podium | 9th | `qual_position_imputed` +1.388377 | `constructor_form_podiums_last10` -0.419033 |
| `prediction_625_812` — Élie Bayol, 1953 French GP | 0.007256 | Non-podium | 19th | `constructor_season_races_before` +0.063759 | `constructor_form_podiums_last10` -0.470623 |
| `prediction_579_803` — Juan Fangio, 1954 British GP | 0.607756 | Podium | 4th | `grid` +0.945912 | `driver_career_starts` -0.095152 |
| `prediction_304_683` — Denny Hulme, 1967 French GP | 0.378763 | Podium | 2nd | `constructor_form_podiums_last10` +0.855426 | `is_front_row` -0.039779 |

The Juan Fangio case is the one false-positive predicted podium. These five
outcomes measure the saved classifier on this small selected set; they do not
measure the 30 generated explanations. The separate 30/30 top-feature score
measures explanation fidelity, while the 26/30 exact-value result and prose
examples above expose narrower numerical and interpretation errors.

## Error analysis by stage

| Stage | Evidence | Meaning or next check |
| --- | --- | --- |
| Intent | Rule mode had 33 uncertain predictions among 36 errors on the frozen 60-question set. A later singular-`win` question also initially failed. | Unusual phrasings are a major weakness. The `win` pattern was fixed, but a new independent set is needed to measure the update. |
| Entity | `Schumacher` alone triggers clarification in QA. | Deliberate refusal to guess, not a verified entity error. |
| Query | 47/47 live graph checks passed; two QA items had valid empty results. | No query failure was observed. Empty data must stay empty. |
| Model row reading | GPT-OSS 20B gave only 12 of 20 retrieved German GP classification drivers in zero-shot and 13 of 20 in few-shot. Its few-shot Norris/Sainz qualifying answer reverses who was ahead nine times. | Three of the four correctness failures arise from missing list rows or a reversed comparison. |
| Hallucination and unsupported scope | Qwen zero-shot added `Simone (Toto)` to the Silverstone race-count answer. GPT-OSS 20B said both drivers finished all shared races, which the retrieved comparison does not establish. Its zero-shot race classification falsely said the rows contain only finishers. | The answer-level notes identify ten faithfulness failures across the 270 reviewed outputs. |
| Prediction explanation | All 30 name the correct top positive/negative features, but GPT-OSS 20B zero-shot for `prediction_579_803` adds rounded `0.61` and `60.8%` beside the exact probability. GPT-OSS 120B zero-shot misstates the sum of three SHAP values. | Top-feature fidelity is 30/30; broader exact-value and interpretation checks still find errors. |

## Human ratings, measured improvement, and limitations

The qualitative evaluation uses the completed **270-answer review** across
zero-shot and few-shot prompts. Its zero-shot portion includes the required
40 distinct questions (four for each of ten graph intents) answered by all
three compared models: **120/120** required question/model answers received a
manual fluency score and causal-language flag. The older 120-row CSV was a
preview of this subset and was not used for the reported ratings.

The raters used the [review screen's rubric](../evaluation/review_full_qa_app.py):

| Fluency score | Meaning used during rating |
| ---: | --- |
| 1 | Unreadable. |
| 2 | Difficult to understand. |
| 3 | Understandable but awkward. |
| 4 | Clear. |
| 5 | Clear and natural. |

The causal-language flag was **yes** only when an answer claimed that a
factor caused a driver's race result, such as claiming a starting position
caused a podium finish. Reported results, data sources, calculations, and
statements about what the model relied on were marked **no**. Raters entered
the scores and flags by hand; no ratings were generated from this rubric.

The [local review screen](../evaluation/README.md#full-270-answer-graph-review)
assigned three model answers for each question/prompt style to one rater.
[Rater 1](../evaluation/results/groq_full_qa_rater_1.json) and
[Rater 2](../evaluation/results/groq_full_qa_rater_2.json) each scored 135
different answers. Within the required 120-answer zero-shot subset, they
scored 57 and 63 respectively. Their [assignments](../evaluation/results/groq_qa_rater_assignments.csv)
and [summary](../evaluation/results/groq_full_qa_human_summary.json) preserve
the rater identity and scores. Both assignments are complete (**270/270**
total; Rater 1 mean fluency `4.14`, Rater 2 mean fluency `3.92`, **0/270**
causal flags). Correctness and faithfulness are reported separately in the
answer-level label file above:

| Model | Style | Answers | Rater 1 Mean | Rater 2 Mean | Combined Mean | Causal Flags |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-120b` | `zero_shot` | 45 | 3.95 | 3.96 | 3.96 | 0 |
| `openai/gpt-oss-120b` | `few_shot` | 45 | 4.13 | 3.95 | 4.04 | 0 |
| `openai/gpt-oss-20b` | `zero_shot` | 45 | 4.52 | 3.96 | 4.22 | 0 |
| `openai/gpt-oss-20b` | `few_shot` | 45 | 4.29 | 3.95 | 4.13 | 0 |
| `qwen/qwen3.8-27b` | `zero_shot` | 45 | 4.00 | 3.71 | 3.84 | 0 |
| `qwen/qwen3.8-27b` | `few_shot` | 45 | 3.96 | 4.00 | 3.98 | 0 |

Because the two 135-answer assignments do not overlap, this table does not
report between-rater agreement. Fluency scores alone do not establish the
separately reviewed correctness, faithfulness, or prediction explanation
fidelity metrics above. The course wording says
"for two raters" but does not explicitly state whether both must score each
answer. The completed split covers every required question/model answer;
a second pass is needed only if the rubric expects duplicate independent
scores per answer.

### Zero-shot versus few-shot and measured improvement

On the first (zero-shot) run, **faithfulness** was the weakest binary quality
metric: 128/135, compared with 133/135 for correctness. The improvement was
adding the format-only few-shot examples already implemented in the prompt.
The [paired check](../evaluation/results/groq_fewshot_improvement.json) verifies
the same 45 questions, three model IDs, resolved entities, retrieved rows,
scope, and task rules for all **135 model/case pairs**; only the examples were
added to the prompt. These are saved genuine model responses, not simulated
or newly generated answers.

| Metric | Zero-shot before | Few-shot after | Change |
| --- | ---: | ---: | ---: |
| Correctness | 133/135 (98.5%) | 133/135 (98.5%) | 0 |
| Faithfulness | 128/135 (94.8%) | 132/135 (97.8%) | +4 answers (+3.0 percentage points) |

Six faithfulness failures were fixed and two new failures appeared; one
remained. For example, Qwen's zero-shot Silverstone answer invented
`Simone (Toto)`, while its few-shot answer stayed within the retrieved row.
Conversely, GPT-OSS 20B's few-shot Norris/Sainz qualifying answer introduced
a reversed ahead relationship. This is a measured improvement on this fixed
set, with regressions and no claim of statistical significance. It reuses the
same zero/few-shot comparison; no third prompt experiment is claimed.

The system also improved singular-`win` recognition and app-level fallback
handling. Those changes are documented separately and are not credited with
the measured faithfulness gain above.

Current limitations include weak rule-classifier generalization, bounded
graph coverage, provider rate limits, and one-reviewer answer-quality labels
on 45 fixed questions. The few-shot gain is small and does not imply better
performance on unseen phrasings. The prompt still permits verbose answers
that round values or make unsupported interpretive claims.
SHAP describes model reliance, not a causal guarantee. A full manual browser
walkthrough and fresh-setup check remain before submission.
