# Milestone 3 Member 3 evaluation: partial run

Run date: 2026-12-06 (Africa/Cairo). This is **not a final model comparison**.

## Verified inputs and local prediction checks

- The 50 labelled QA cases routed 50/50 as expected. The 47 graph cases executed their registered, parameterised Cypher templates on the live Neo4j graph and matched the independently calculated CSV facts 47/47. Gold rows were obtained at evaluation time, then frozen so model/style comparisons receive the same rows.
- Of the 48 LLM-eligible cases, 45 have nonempty graph rows, two are empty graph results, and one is out of scope. The latter three bypass the provider by design. Clarification and prediction-view cases remain in the routing evaluation.
- The five saved M1 historical prediction cases include both predicted classes. Local SHAP additivity checks passed 5/5; predicted podium class matched the known outcome in 4/5. This five-case check is not a generalization estimate. Post-race outcomes are excluded from the prepared LLM explanation contexts.

## Provider comparison status

| Item | Count |
| --- | ---: |
| Planned real-data answer records, 48 cases x 3 fixed models x 2 prompt styles | 288 |
| Saved records | 123 |
| Genuine provider answers | 49 |
| API fallback records | 74 |
| Combinations not yet attempted | 165 |
| Successful zero-shot answers in the partial two-rater sheet | 25 |

The API fallback text is an application response from retrieved facts, **not** an LLM answer and must not enter model correctness, faithfulness, or fluency denominators. The three selected IDs are in `src/llm_models.py`. Each successful record stores the exact question, retrieved rows, prompt style, answer, latency, and provider-reported input/output tokens. `llm_auto_summary.json` groups usage by model/style and records availability separately.

A diagnostic provider request returned HTTP 429 with `limit_source=openrouter_free_tier_daily`. The key's nonsecret metadata reported a free-tier account. [OpenRouter's free-model documentation](https://openrouter.ai/collections/free-models/) states a 50-request-per-day cap and a 20-request-per-minute cap; failed attempts count toward the daily cap. This explains why continuing the run immediately would only add fallback records. Earlier failures in the run cannot all be assigned to the daily cap because the user-facing error record intentionally does not retain the underlying HTTP reason. The runner now stops on HTTP 429 and spaces live requests by 3.2 seconds by default.

The numeric review heuristic found zero **candidate** unsupported numbers among the 49 provider answers. This does not prove correctness or faithfulness: it checks numeric token presence, not whether a value was used with the right meaning or whether unsupported nonnumeric claims were made. No model quality ranking or zero/few-shot improvement claim is justified yet.

### Five-question pilot comparison

Five of the saved graph questions have all six requested model/style answers (30 answers total). A manual read of these 30 responses found that each gave the requested name and numerical value from its retrieved row. These five questions ask for Hamilton's 2021 points, wins, and average finish; his average finish at Monza; and Ferrari's 2021 points. This is a narrow scalar-answer sample, and the review has **not** formally scored every claim for faithfulness.

| Fixed model | Answers | Mean latency | Mean provider output tokens | Mean visible answer length |
| --- | ---: | ---: | ---: | ---: |
| Liquid LFM 3 1.7B | 10 | 3.01 s | 610.9 | 371 characters |
| Baidu ERNIE 5.5 Flash Preview | 10 | 1.95 s | 254.8 | 282 characters |
| NVIDIA Nemotron 3 Ultra | 10 | 7.38 s | 219.6 | 263 characters |

On this sample, Baidu returned faster on average; NVIDIA used the fewest reported output tokens; Liquid's visible answers were longest. Provider output-token counts need not equal visible answer length. Five similar questions are insufficient to rank the models for all intents or explanation fidelity.

## Human review rubric

`llm_human_ratings_partial.csv` contains the genuine **zero-shot** answers available for the rating sheet, with their actual retrieved rows and scope. Two people should independently fill `fluency_rater_1_1_to_5` and `fluency_rater_2_1_to_5`; each should also fill their corresponding `causal_rater_*_yes_no` column. Use 1 = unreadable, 2 = difficult, 3 = understandable but awkward, 4 = clear, 5 = clear and natural. Mark causal language **yes** if the answer says a feature *caused* a race outcome instead of saying the model relied on that feature. Reviewers should fill `correctness_yes_no` only when the answer addresses the question with the correct row values, and `faithfulness_yes_no` only when every claim is supported by the frozen context. Add short evidence in `review_notes` for a "no". The two-rater fields must remain independent; do not invent scores.

The PDF requires four distinct questions per intent, **40 questions total**, with answers from every compared model in the qualitative sheet. With the three selected models, a single consistent zero-shot style yields **120 answer rows**. The PDF separately requires a zero-shot versus few-shot comparison on the same models and rows; it does **not** explicitly require both styles to be rated by humans for all 40 questions. The broader 288-record runner collects both styles across all eligible cases as our evaluation design, not as a minimum imposed by the PDF. The partial sheet is for early review only. Out-of-scope refusal is implemented in the application before any model call; it measures application behavior, not model refusal skill.

## Resume commands from repository root

After the free quota resets, run:

```powershell
python -m milestone3.evaluation.run_real_llm_eval --all --retry-errors --output milestone3/evaluation/results/llm_real_records.jsonl
python -m milestone3.evaluation.run_real_llm_eval --all --output milestone3/evaluation/results/llm_real_records.jsonl
python -m milestone3.evaluation.run_prediction_llm_eval
python -m milestone3.evaluation.score_llm_eval
```

The first command replaces previously failed combinations while retaining an attempt count. The second fills unattempted combinations. Each command stops if the provider returns 429; repeat after a later quota reset. The prediction command compares the same five local M1 contexts across the fixed models and both prompt styles. The final scoring command creates the zero-shot `llm_human_ratings.csv` once all selected 40 questions have answers from every compared model; it will never overwrite existing human ratings.

After human review, report correctness, faithfulness, fluency, causal-language flags, explanation fidelity, and errors by intent, entity, query, row reading, and unsupported claims. Then choose the weakest measured stage, implement one improvement, and rerun the same frozen cases. Those tasks remain pending; the API limit and two independent human ratings prevent a final submission claim today.
