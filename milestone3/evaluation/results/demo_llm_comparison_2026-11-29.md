# Demonstration LLM comparison — 2026-11-29

This is a connection and comparison check, **not** a Milestone 3 quality
evaluation. All three models received the same zero-shot prompt, question,
three named demonstration rows, and scope. The rows were fabricated solely for
this check and do not represent Formula 1 results.

Question: “Which driver had the most podiums in these 2022 rows?”

Rows: Sample A = 4, Sample B = 2, Sample C = 3. Scope: demonstration rows only;
not real Formula 1 results; sprint races excluded.

| Fixed model ID | Observed answer | Latency | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| `liquid/lfm-3-1.7b:free` | Sample A, 4; stated demonstration scope | 4.04 s | 253 | 554 |
| `baidu/ernie-5.5-flash-preview:free` | Sample A, 4; stated demonstration scope | 1.58 s | 261 | 197 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | Sample A, 4; stated demonstration scope | 6.32 s | 269 | 238 |

The serialized prompt and retrieved rows matched across these requests. Each
answer identified the largest supplied count and avoided claiming the sample
rows were real F1 data. This single easy case does not rank the models or
measure hallucination rates. Provider-reported token counts include whatever
the provider counts as completion tokens; they may exceed visible answer text.

Google Gemma 4 26B A4B and 31B free endpoints were also attempted, but both
returned the `API connection error` fallback. A direct check of the identical
Gemma 26B prompt returned HTTP 429 (rate limited), so Gemma was not selected
for this initial fixed-model set. The failed attempts remain in the ignored
local JSONL record at `milestone3/logs/demo_llm_comparison.jsonl`.

Model listings: [Liquid LFM3 1.7B](https://openrouter.ai/liquid/lfm-3-1.7b:free),
[Baidu ERNIE 5.5 Flash Preview](https://openrouter.ai/baidu/ernie-5.5-flash-preview:free),
and [NVIDIA Nemotron 3 Ultra](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b:free).

Next evaluation step: run the fixed models on real named rows from the
deterministic Neo4j templates, with reviewed gold facts, both zero-shot and
few-shot prompts, and the required quality and latency measures.
