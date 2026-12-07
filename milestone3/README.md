# Milestone 3: Formula 1 Graph-RAG Assistant

The Milestone 3 application integrates intent classification and entity resolution ([`member1/`](member1/)), deterministic Neo4j knowledge-graph retrieval (`src/retrieval_engine.py`, `src/cypher_templates.py`), grounded two-model answer comparison (`src/grounded_answer.py`), saved Milestone 1 podium prediction with local SHAP explanations (`src/prediction.py`, `src/prediction_explanations.py`), session management (`src/session_state.py`), subgraph visualization (`src/graph_visualization.py`), and JSONL turn logging (`src/tracing.py`) inside [`app.py`](app.py).

Read [`HANDOFF.md`](HANDOFF.md) and [`docs/architecture.md`](docs/architecture.md) for module contracts, evaluation status, and pipeline architecture.

## Run the Streamlit App

From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run milestone3/app.py
```

Copy [`../.env.example`](../.env.example) to an untracked `.env` at the repository root with your local `NEO4J_*` credentials (and `OPENROUTER_API_KEY` / `LLM_API_KEY` for live LLM comparisons). Never commit `.env` or `milestone2/config.txt`. If OpenRouter credentials are unavailable or a request fails, the app displays `API connection error` and renders a factual fallback from retrieved Neo4j rows.

### Views & Capabilities
- **Chat & Graph-RAG View:** Supports multi-turn follow-ups via a visible entity cache, clickable disambiguation cards for missing/ambiguous slots, side-by-side comparison of two selected OpenRouter models (`zero_shot` or `few_shot`), a 4-tab Retrieval Trace drawer (interactive SVG / Matplotlib subgraph, node & edge tables, relationship statements, raw rows, and parameterized Cypher), and sanitized JSONL turn logs in `milestone3/logs/`.
- **Podium Prediction View:** Provides **Historical Race Lookup** (with optional strictly pre-race Neo4j graph context prior to the race date) and **Manual What-If Simulator** (15 inputs from `artifacts/feature_spec.json` with distinct default vs. edited styling, strict range/type validation that refuses invalid inputs without returning a probability, probability gauge pinned at threshold `0.29`, local SHAP log-odds breakdown, and optional 2-model explanation excluding post-race outcomes).

### Refused Question Types, Features & Unchanged Graph Schema
- **Refused (`out_of_scope`) questions:** Topics outside historical Formula 1 KG coverage or pre-race podium prediction (e.g., driver salaries, weather forecasts, live lap telemetry/tyre compounds, sprint bonus points, or non-F1 queries) bypass Neo4j and the LLM API cleanly, return no retrieval trace, and leave the cached entities intact. Empty Neo4j results likewise bypass the LLM and state that the graph has no data.
- **Pre-race feature computation:** `src/pre_race_features.py` reconstructs the exact 15 Milestone 1 features from versioned `milestone1/data/raw/` CSVs using only canonical records strictly dated before the target race (`date < target_date`), loading the saved LightGBM model and median imputer from [`artifacts/`](artifacts/) without retraining.
- **Unchanged Milestone 2 graph schema:** All 37 registered Cypher templates read the immutable Milestone 2 labels (`Driver`, `Constructor`, `Race`, `Circuit`, `Season`, `Result`, `Qualifying`, `PitStop`, `Status`) and relationships via parameterized read transactions; the LLM never writes or executes Cypher.

## Verification & Evaluation Commands

```powershell
python -m unittest discover -s milestone3/member1/tests -v
python -m unittest discover -s milestone3/tests -v
python -m milestone3.member1.demo
```

To test live Neo4j + OpenRouter integration from the terminal (`scripts/check_real_qa.py`, not the scored three-model evaluation):

```powershell
python -m milestone3.scripts.check_real_qa
```

See [`docs/llm_contract.md`](docs/llm_contract.md), [`docs/member2_integration.md`](docs/member2_integration.md), and [`evaluation/results/llm_partial_report.md`](evaluation/results/llm_partial_report.md) for the three-model LLM evaluation status and remaining human ratings.
