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
alongside existing app refusal, latency, and token measurements. It does not
claim complete semantic correctness, faithfulness, or explanation fidelity;
the flagged outputs and unsupported factual claims still need review.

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
The separate objective LLM audit above checks names, values, and prediction
features; full correctness and faithfulness still need answer-level review.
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
for zero-shot and few-shot prompts; correctness and faithfulness are evaluated
separately. **This split does not fulfill the pictured two-rater requirement
for every model answer to those 40 questions**, because each answer is rated
by only one person. No human score is claimed while the files are incomplete.

### Earlier 120-row CSV workflow

The CSV and its summarizer predate the expanded, divided review screen. The
summarizer requires correctness and faithfulness labels in addition to the
two raters' fluency and causal fields, so completing the new review screen
alone does **not** make that command ready to run. Keep this distinction when
assembling the final report.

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

To regenerate the final zero-shot sheet from the repository root after the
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
   fluency. Every row needs all six rating fields filled before final scores
   can be reported. Record the raters' names or roles in the final report.

## Add the completed ratings to the report

From the repository root, after the two raters finish the **final** sheet:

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
