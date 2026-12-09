# System Architecture

## End-to-End Pipeline

Milestone 3 connects natural-language Formula 1 question answering, deterministic read-only Neo4j retrieval, grounded LLM comparisons, and pre-race Milestone 1 podium prediction inside a two-view Streamlit application ([`app.py`](../app.py)).

```mermaid
flowchart LR
    M2CSV[Milestone 2 source data] --> INGEST[Milestone 2 preprocessing and graph load]
    INGEST --> KG[(Shared immutable Neo4j knowledge graph)]
    Q[User question or follow-up] --> PARSE[Intent and entity resolution]
    PARSE -->|missing or ambiguous| CLARIFY[Chat clarification]
    PARSE -->|out of scope| REFUSE[Chat refusal without retrieval]
    PARSE -->|graph question| CACHE[Session entity cache]
    CACHE --> RETRIEVE[Named parameterized Cypher template]
    RETRIEVE --> KG
    KG --> RETRIEVE
    RETRIEVE -->|named rows and scope| ANSWER[Two grounded LLM answers]
    ANSWER --> CHAT[Chat interface]
    RETRIEVE -->|trace and graph tables| CHAT
    CHAT --> LOG[(Ignored JSONL turn log)]
    PARSE -->|prediction intent| PVIEW[Prediction interface]
    RAW[Versioned Milestone 1 raw history] --> FEATURES[Strictly pre-race feature computation]
    PVIEW --> FEATURES
    FEATURES --> MODEL[Saved Milestone 1 model and preprocessing]
    MODEL --> SHAP[Probability, class, and local SHAP]
    KG -->|races strictly before target date| PCTX[Bounded prediction graph context]
    SHAP --> EXPLAIN[Grounded LLM explanation]
    PCTX --> EXPLAIN
    SHAP --> PVIEW
    EXPLAIN --> PVIEW
```

## Module Responsibilities

1. **Intent & Entity Parsing (`milestone3/member1/`):** Classifies the question into one of the 12 shared contract labels using `rule`, `embedding` (`BAAI/bge-small-en-v1.5`), or `hybrid` mode, resolves canonical entity IDs against `milestone1/data/raw/` restricted to Milestone 2 graph IDs, and flags missing or ambiguous slots without guessing.
2. **Session State & Orchestration (`src/session_state.py`, `src/app_controller.py`):** Maintains `ConversationSession` (`last_intent`, `last_metric`, and resolved entity slots), displays `updated` vs. `preserved` slot tags in the UI, preserves the cache untouched across `out_of_scope` turns and clarification prompts, and exposes clickable disambiguation options.
3. **Deterministic Graph Retrieval (`src/cypher_templates.py`, `src/neo4j_client.py`, `src/retrieval_engine.py`, `src/retrieval_trace.py`):** Executes only team-approved parameterized read-only Cypher templates—the LLM never writes, selects, or executes Cypher. Detail queries return bounded node/edge subgraphs and relationship statements (`None` on out-of-scope turns).
4. **Grounded LLM Comparison (`src/grounded_answer.py`, `src/groq_client.py`, `src/openrouter_client.py`):** Sends identical `PERSONA / CONTEXT / TASK` prompts containing only retrieved rows and data scope to two user-selected models side by side. Empty results and out-of-scope questions bypass the LLM API; failed calls surface exact `API connection error` plus a factual row fallback.
5. **Pre-Race Podium Predictor & SHAP (`src/prediction.py`, `src/pre_race_features.py`, `src/prediction_explanations.py`):** Loads the saved Milestone 1 LightGBM model, median imputer, `feature_spec.json`, and `model_metadata.json` (`threshold = 0.29`) without retraining. Separates `actual_outcome` strictly as post-race display metadata—never passing it into model inputs or LLM explanation prompts—and explains local log-odds contributions as associative model reliance rather than causal effects.
6. **Subgraph Visualization & Turn Logging (`src/graph_visualization.py`, `src/tracing.py`):** Renders an inline zero-CDN interactive SVG graph, deterministic Matplotlib fallback PNG, node/edge tables, SHAP bar chart, and probability gauge, while appending secret-redacted JSONL turn logs under ignored `milestone3/logs/`.
