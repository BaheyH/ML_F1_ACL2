# Milestone 3: Formula 1 Graph-RAG assistant

**Current status:** the complete app is not yet implemented. Member 1 has
defined 12 intent labels and built classification and entity extraction in
[`member1/`](member1/). Member 2 has implemented 37 team-approved Neo4j query
templates, saved-model prediction, and local explanations. Member 4 still needs
to connect the stages in the chat and prediction views. Member 3's grounded
answer and OpenRouter code works with demonstration rows, while real-data LLM
evaluation remains pending.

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
