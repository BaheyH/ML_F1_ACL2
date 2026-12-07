# Member 3: grounded answers

`src.grounded_answer.GroundingContext` is the interface from retrieval to the
language model. Member 1/2 or the integration layer provides `question`,
`intent`, resolved `entities`, named `rows`, and an explicit `scope` describing
what the data covers and excludes. No Cypher or database connection enters the
model prompt.

`src.openrouter_client.OpenRouterClient.from_env()` is the OpenRouter adapter.
It reads `OPENROUTER_API_KEY` or `LLM_API_KEY` from process environment, then
the repository's ignored `.env` file. It sends the prompt to the selected
OpenRouter model ID and returns its text and provider reported token counts.
The module does not silently estimate missing token counts. The key is never
included in model prompts, answer records, or the client's representation.
Install dependencies with `pip install -r requirements.txt` before
running the full application.

`src.groq_client.GroqClient.from_env()` implements the same `complete()`
interface for Groq. It reads only `GROQ_API_KEY` from the ignored root `.env`
or process environment. The Groq model lineup is `openai/gpt-oss-120b`,
`openai/gpt-oss-20b`, and `qwen/qwen3.8-27b`. These are **different models**
from the OpenRouter pilot, so their records are saved separately and cannot
be merged into a same-model comparison. The adapter uses Groq's documented
OpenAI-compatible chat endpoint and an explicit client identifier; the first
pilot exposed a Cloudflare 1010 block on Python's default urllib identifier,
which the explicit identifier resolved.

To use the Groq lineup from the repository root:

```powershell
python -m milestone3.scripts.check_real_qa --provider groq
python -m milestone3.evaluation.run_real_llm_eval --provider groq --all --retry-errors
python -m milestone3.evaluation.run_prediction_llm_eval --provider groq
python -m milestone3.evaluation.score_llm_eval --provider groq
python -m milestone3.evaluation.summarize_human_ratings --provider groq --update-report
```

The real-data runner writes `evaluation/results/groq_llm_records.jsonl` and
spaces Groq requests by ten seconds by default to leave room under per-minute
token limits. It stops on provider HTTP failures so a batch does not fill the
results file with application fallbacks. The score command writes a separate
Groq summary and, once the selected 40 questions have three successful
zero-shot answers each, a Groq human rating sheet. The existing OpenRouter
results and commands remain available for audit. **Groq is the current default
provider** for the terminal smoke script and evaluation commands; pass
`--provider openrouter` explicitly to continue the earlier lineup.

`compare_models(context, (model_a, model_b), client)` gives two labelled answers
for identical retrieved facts and identical prompt text. A failed call gives
`error="API connection error"` and an answer listing the exact retrieved values.
Empty results and out-of-scope intents bypass the model. The Streamlit owner
can render `Comparison.answers` in two columns and log the records returned by
`comparison_records` together with the Cypher retrieval trace.

`evaluation/evaluate_llms.py` runs the same contexts through at least three
models and both prompt styles. It records prompts, outputs, latency, and token
counts. Correctness, faithfulness, refusal, and explanation fidelity require
real evaluation cases and reviewed gold facts before scoring. Select three
fixed model IDs for comparable evaluation; the `openrouter/free` router picks
models dynamically and is suitable only for a connection smoke test. The evaluator
must not treat the mock answers used in unit tests as project results.

The live comparison runner now obtains gold rows by executing each approved
template at evaluation time. It first verifies all 47 graph QA cases against
independent CSV calculations and all 50 routes, then freezes those actual
Neo4j rows for the three selected models and both prompt styles. The 48
LLM-eligible cases are 45 nonempty graph results, two empty results, and one
out-of-scope refusal. Clarification and prediction-view cases are evaluated
in the routing report rather than sent to a model. Run from the repository root:

```powershell
python -m milestone3.evaluation.run_real_llm_eval --provider openrouter --prepare-only
python -m milestone3.evaluation.run_real_llm_eval --provider openrouter --limit 1
python -m milestone3.evaluation.run_real_llm_eval --provider openrouter --limit 1 --retry-errors
python -m milestone3.evaluation.run_real_llm_eval --provider openrouter --all --output milestone3/evaluation/results/llm_real_records.jsonl
python -m milestone3.evaluation.run_real_llm_eval --provider openrouter --all --retry-errors --output milestone3/evaluation/results/llm_real_records.jsonl
python -m milestone3.evaluation.run_prediction_llm_eval --provider openrouter --prepare-only
python -m milestone3.evaluation.run_prediction_llm_eval --provider openrouter
python -m milestone3.evaluation.score_llm_eval --provider openrouter
```

The OpenRouter one-case pilot writes an ignored JSONL file under `milestone3/logs/`.
The full command writes versioned evaluation records. Each completed response
is appended immediately, and rerunning the same command skips saved
model/style/case combinations after verifying their frozen facts still match.
API failures are recorded as `API connection error` fallbacks. Pass
`--retry-errors` with the same output path to retry only failed combinations;
the runner replaces each failed record and keeps its attempt count. It stops on
HTTP 429 and spaces calls by 3.2 seconds by default to respect the free tier's
minute limit. `run_prediction_llm_eval.py` uses five locally verified M1/SHAP
cases, including both predicted classes; its prompts exclude actual outcomes.
`score_llm_eval.py` writes an automated usage/error summary and, after the
selected **zero-shot** answers are present, a 40-question/120-answer human
rating sheet (four questions per graph intent, three models). The PDF also
requires a zero/few-shot comparison on the same models and rows, but does not
explicitly require both styles to receive human ratings on all 40 questions.
Use `--rating-style few_shot` to choose that style for the human sheet instead.
Use `--partial-sheet <path>` to generate a separate early-review sheet with
only provider answers already obtained in the selected style. Its numeric
flags are review hints, not correctness or faithfulness scores. See
[`evaluation/results/llm_partial_report.md`](../evaluation/results/llm_partial_report.md)
for the observed partial run, human rubric, and remaining work. Empty and
out-of-scope cases bypass the provider, so their refusals are application
behavior rather than model behavior.

`src.llm_models.DEFAULT_MODEL_IDS` now holds the three fixed Groq comparison
IDs. `OPENROUTER_MODEL_IDS` retains Liquid LFM3 1.7B, Baidu ERNIE 5.5 Flash
Preview, and NVIDIA Nemotron 3 Ultra for the earlier pilot.
`python -m milestone3.scripts.compare_demo_llms` compares them on one identical
demonstration context and saves raw records in ignored `milestone3/logs/`.
These demonstration answers do not count as the final evaluation; final scores
need real graph rows and reviewed gold facts.

`python -m milestone3.scripts.check_real_qa` is a separate real-data terminal
smoke check. It parses one question with Member 1's rule pipeline, executes the
approved Member 2 template against Neo4j, prints the actual named rows, and
sends only those rows and scope to one selected model. Its default question is
Hamilton's 2021 podium count. Options `--question`, `--model`, and `--style`
choose another question, model, or prompt style. It is not a substitute for the
required three-model, zero/few-shot evaluation.

Google Gemma 4 free variants were considered but returned HTTP 429 on the
demonstration comparison prompt. The direct public model listing alone does
not guarantee that a free endpoint will accept a particular request.

Known limitation: a prompt cannot guarantee that a model obeys the grounding
rule. The final evaluation should check returned names and numbers against
retrieved rows and flag unsupported claims; do not present unverified model
answers as confirmed facts.
