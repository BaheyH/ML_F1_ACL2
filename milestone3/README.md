# Milestone 3

For current member ownership, completed work, test evidence, and next steps,
read [HANDOFF.md](HANDOFF.md). Update it after meaningful implementation or
evaluation changes.

Run the app from the repository root:

```powershell
streamlit run milestone3/app.py
```

Before running the completed application, copy `.env.example` to `.env` and
provide valid Neo4j and LLM credentials.

To check the OpenRouter connection and grounded answer path independently of
Neo4j, run from the repository root:

```powershell
python -m milestone3.scripts.check_openrouter
```

This sends one request through `openrouter/free` using demonstration rows, not
real race data. It prints connection status, answer, token usage, and latency.
The router may choose a different model each time; use a fixed model ID for
project evaluation, for example with `--model provider/model-id`.

To compare the three fixed free models on identical demonstration rows, run:

```powershell
python -m milestone3.scripts.compare_demo_llms
```

This makes three live requests and writes detailed records to the ignored
`milestone3/logs/` directory. It does not produce project evaluation scores.
