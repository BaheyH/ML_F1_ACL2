# Milestone 3 evaluation and human ratings

The 50 QA inputs are in [`graph_retrieval_qa.json`](graph_retrieval_qa.json). The
live evaluator runs the correct registered Cypher template and checks its
returned facts against an independent CSV calculation. The model comparison
runner freezes those **actual graph rows** for every model and prompt style.
The five local prediction explanation cases are in
[`results/prediction_local_cases.json`](results/prediction_local_cases.json).

The objective parts of the saved LLM comparison can be reproduced without
API access:

```powershell
python -m milestone3.evaluation.audit_saved_llm_answers
```

This writes `results/groq_llm_exact_fact_audit.json` and a per-answer flag CSV.
It checks exact answer-bearing names/numbers and top prediction features,
alongside existing app refusal, latency, and token measurements. The separate
answer-level reviews now score correctness and faithfulness for all 270 saved
model answers. Reproduce their labels, validated summary, prediction feature
fidelity, and paired zero/few-shot result with:

```powershell
python -m milestone3.evaluation.materialize_qa_quality_review
python -m milestone3.evaluation.score_answer_quality
python -m milestone3.evaluation.score_prediction_fidelity
python -m milestone3.evaluation.summarize_fewshot_improvement
```

The label materializer refuses a changed answer corpus, and the summarizer
checks each answer's SHA-256. Correctness requires the requested facts and
complete requested lists; faithfulness requires every substantive claim to be
supported by the frozen rows or scope. Numerically equivalent wording is
accepted for these reviewed labels, while exact decimal spelling is reported
separately by the original audit. `no` labels have row-level evidence notes.
The feature-fidelity metric tests the strongest positive and negative local
SHAP features and their directions; it does not certify every explanatory
sentence. The zero/few result reuses genuine saved calls on identical rows,
with few-shot examples as the single prompt change. No third prompt run is
claimed.

## Where the rating sheet is

### Full 270-answer graph review

The team chose to review **all 270 genuine Groq graph answers**, not only the
120-answer qualitative subset. Run this local review screen from the repository
root after installing `requirements.txt`:

```powershell
python -m streamlit run milestone3/evaluation/review_full_qa_app.py
```

Assign one person **Rater 1** and a different person **Rater 2**. The 270
answers are divided into 90 question/style groups of three model answers.
Each rater gets 45 groups, or **135 distinct answers**, with no overlap.
The exact assignments are in
[`results/groq_qa_rater_assignments.csv`](results/groq_qa_rater_assignments.csv).
Each person selects only their assigned number in the screen. The
screen shows the question, actual retrieved graph rows, data scope, and one
answer at a time; model and prompt-style labels are hidden during rating.
The same question can appear three or six times for one rater because each
model/prompt-style answer is a separate item. The picker shows the answer
version within that question and the count of answers still remaining.
The human fields are fluency (1–5) and causal language, with optional notes.
For graph answers, select causal **yes** only when the answer claims a factor
caused a real race result. A statement about where a number came from or how
it was calculated is **no**. It is valid if nearly all factual answers are
marked **no**; do not invent a causal claim to vary the ratings.
The separate answer-level quality review above scores correctness and
faithfulness; these are distinct from the two human fluency ratings.
`Save and continue` writes progress
immediately to separate versionable files under `results/`:
`groq_full_qa_rater_1.json` and `groq_full_qa_rater_2.json`. Use the
**Show completed answers for correction** option to revise a score. Do not
share one rater's scores with the other until both are finished.

Check progress without starting the UI:

```powershell
python -m milestone3.evaluation.full_qa_review
```

After both raters finish, write a paired fluency/causal summary with
`python -m milestone3.evaluation.full_qa_review --write-summary`. It reports
each rater's assigned model/style scores. The split has no overlapping answers,
so it cannot report between-rater agreement. It does not
claim correctness or faithfulness from fluency ratings.

The review set contains 45 answerable graph questions × 3 models × 2 prompt
styles. It excludes the 18 app-generated empty-result/refusal records and all
30 prediction explanations. The existing 120-row CSV below contains the
original 40-question subset. The two JSON review files support fluency comparisons
for zero-shot and few-shot prompts; correctness and faithfulness are in the
separate 270-answer quality label file. Both raters completed 135 distinct answers each. The original
120-answer zero-shot subset is covered by this split: Rater 1 scored 57 and
Rater 2 scored 63. The pictured wording does not explicitly say whether
each answer needs two independent scores; a second pass would be needed only
if that interpretation is required. The split cannot measure rater agreement.
The completed correctness/faithfulness evaluation covers all 270 saved model
answers, not just the 120-answer qualitative subset. The 18 app-generated
refusals/empty responses and 30 prediction explanations have separate checks.

### Earlier 120-row CSV workflow

The CSV and its summarizer predate the expanded, divided review screen. The
steps below document that older workflow only; **do not run its summarizer
for the current report**. Its six rating columns remain blank. The completed
270-answer correctness/faithfulness labels, the two disjoint 135-answer
fluency/causal reviews, and their summaries are stored separately and already
used in [`docs/report.md`](../docs/report.md).

- [`results/llm_human_ratings_partial.csv`](results/llm_human_ratings_partial.csv)
  has **25 genuine zero-shot OpenRouter answers** from the earlier pilot. It is
  for preview; its human rating cells are blank. Do not rate API fallback text.
- The completed Groq comparison generated
  [`results/groq_llm_human_ratings.csv`](results/groq_llm_human_ratings.csv)
  with **120 zero-shot answer rows from 40 distinct questions**. Its ratings
  are blank. See the [Groq baseline report](results/groq_llm_baseline_report.md).
  The PDF also
  requires a separate zero-shot/few-shot comparison on the same rows and
  models, but does not explicitly require both styles to be human-rated for
  all 40 questions.

To regenerate the older zero-shot sheet from the repository root after the
saved model run, first move or back up the existing sheet. The scorer refuses
to overwrite human ratings:

```powershell
python -m milestone3.evaluation.score_llm_eval
```

Groq is the default provider. To score the earlier OpenRouter lineup instead,
pass `--provider openrouter`. Keep those answers in their original files; the
two providers use different fixed model lineups. The same rating columns and
rubric apply.

## How to rate each answer

Each row contains the question, the actual Neo4j result in
`retrieved_rows_json`, the data scope, and one model's answer. Keep the ID,
model, question, retrieved rows, answer, and column headers unchanged. Open
the CSV as UTF-8 in a spreadsheet editor and save/export as CSV UTF-8.

1. A reviewer compares the answer to `retrieved_rows_json` and fills
   `correctness_yes_no`: **yes** only if it answers the question using the
   correct names and values. Fill `faithfulness_yes_no`: **yes** only if every
   factual claim is supported by the retrieved rows and scope. Add a short
   explanation in `review_notes` for a **no**. The
   `unsupported_number_review_hint` is only a prompt to inspect the answer;
   it is not a score.
2. Rater 1 independently fills `fluency_rater_1_1_to_5` and
   `causal_rater_1_yes_no`. Rater 2 independently fills the matching rater 2
   columns without seeing or copying rater 1's scores. Use this fluency scale:
   **1** unreadable, **2** difficult, **3** understandable but awkward,
   **4** clear, **5** clear and natural. Mark causal language **yes** if the
   answer claims a model feature *caused* an outcome rather than saying the
   model relied on it; otherwise mark **no**. Do not infer a causal effect
   from SHAP contributions.
3. Use only `yes` or `no` in yes/no columns and digits `1` through `5` for
   fluency. Every row needs all six rating fields filled to use this older
   summarizer. Record the raters' names or roles in the report.

## Add the completed ratings to the report

For this older workflow only, run from the repository root after completing
all six columns:

```powershell
python -m milestone3.evaluation.summarize_human_ratings --update-report
```

Groq is the default for this report command too. Use `--provider openrouter`
only for the older OpenRouter lineup.

The script checks all 120 expected rows and rating values, writes
`results/groq_llm_human_summary.json`, and inserts a model-by-model table into
[`docs/report.md`](../docs/report.md). It refuses to write final scores if a
row or rating is missing. It reports correctness and faithfulness counts,
mean fluency from both raters, causal-language flags, and rater agreement on
the causal flag. This table is one part of the report; the team must also add
latency/tokens, zero/few-shot comparison, explanation fidelity, error
analysis, improvement comparison, and limitations.

The partial run and provider limit are documented in
[`results/llm_partial_report.md`](results/llm_partial_report.md).
