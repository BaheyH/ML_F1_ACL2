# Milestone 3: Formula 1 Graph-RAG assistant

**Current status:** the complete app is not yet implemented. Member 1 has
defined 12 intent labels and built classification and entity extraction in
[`member1/`](member1/). Member 2 has implemented 37 team-approved Neo4j query
templates, saved-model prediction, and local explanations. Member 4 still needs
to connect the stages in the chat and prediction views. Member 3's grounded
answer layer has been tested with real graph rows. The Groq three-model
graph comparison is complete: 288 records, including 270 successful model
answers across zero-shot and few-shot prompts. See the
[Groq baseline report](evaluation/results/groq_llm_baseline_report.md) and
[LLM contract](docs/llm_contract.md). Human ratings and the improvement
comparison remain. The earlier OpenRouter run was partial because its free
request limit was reached; those results remain separate as
[pilot evidence](evaluation/results/llm_partial_report.md).

Member 1's [`INTENT_CONTRACT.csv`](member1/INTENT_CONTRACT.csv) lists the intent
and metric labels. Member 2's registry covers the graph combinations. A
question classified as `ready` gets a graph answer only after the app connects
the parser, retrieval engine, and answer layer.

Read [HANDOFF.md](HANDOFF.md) for each member's current status, verified tests,
integration boundaries, and next steps. Agents should update it after
meaningful changes.

## Run the current app shell

From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run milestone3/app.py
```

The current app displays only a title and a pending-views message. It does not
yet query Neo4j, compare answers in the UI, or make predictions. The completed
app will require local credentials in the ignored `.env` file; use
[`../.env.example`](../.env.example) as the template and never commit `.env`.

## Check the implemented components

```powershell
python -m unittest discover -s milestone3/member1/tests -v
python -m unittest discover -s milestone3/tests -v
python -m milestone3.member1.demo
```

See [Member 1's README](member1/README.md) for its classifier evaluation and
embedding dependency. To check the OpenRouter connection with demonstration
rows, run `python -m milestone3.scripts.check_openrouter`. To compare the three
fixed models on the same demonstration rows, run
`python -m milestone3.scripts.compare_demo_llms`. These two commands make live
API requests; their outputs are **not** the final Milestone 3 evaluation.
To run one real Neo4j question through Member 1, Member 2, and one selected
model in the terminal (Groq by default), use:

```powershell
python -m milestone3.scripts.check_real_qa
```

The default question asks for Hamilton's 2021 podium count. The command prints
the resolved IDs, registered query name, actual graph rows, model answer, token
counts, and latency. Use `--question`, `--model`, `--style`, and `--provider`
to change the test. This is a real-data smoke check, not the scored
three-model evaluation.

The resumable real-data evaluation and local M1 explanation checks are in
[`docs/llm_contract.md`](docs/llm_contract.md). The Groq baseline report and
[rating guide](evaluation/README.md) state what has been collected and what
still needs human review.
