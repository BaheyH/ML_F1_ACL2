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

`src.llm_models.DEFAULT_MODEL_IDS` holds the three fixed comparison IDs:
Liquid LFM3 1.7B, Baidu ERNIE 5.5 Flash Preview, and NVIDIA Nemotron 3 Ultra.
`python -m milestone3.scripts.compare_demo_llms` compares them on one identical
demonstration context and saves raw records in ignored `milestone3/logs/`.
These demonstration answers do not count as the final evaluation; final scores
need real graph rows and reviewed gold facts.

Google Gemma 4 free variants were considered but returned HTTP 429 on the
demonstration comparison prompt. The direct public model listing alone does
not guarantee that a free endpoint will accept a particular request.

Known limitation: a prompt cannot guarantee that a model obeys the grounding
rule. The final evaluation should check returned names and numbers against
retrieved rows and flag unsupported claims; do not present unverified model
answers as confirmed facts.
