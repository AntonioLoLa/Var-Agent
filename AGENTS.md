# AGENTS.md

Guidance for coding agents (and humans) working in this repository.

## What this is

An agentic football VAR decision system. A structured incident goes through a LangGraph
pipeline: deterministic Python evidence tools, local RAG over IFAB law excerpts, one LLM
reasoning step (Ollama), and a deterministic critic that can reject the draft. Local-first:
no paid APIs, no keys. `README.md` explains the design and reports results; `docs/adr/` records the decisions
behind it (add one when you make a decision of that weight).

## Commands

```bash
make setup           # uv venv (Python 3.12) + pinned deps (CPU-only torch) + editable install
make lint            # ruff + black --check + mypy --strict (all three must pass)
make format          # ruff --fix + black
make test            # full suite, excluding tests marked `network`
make coverage        # tests + coverage report
make serve           # API on :8000, auto-reload (UI dev server: cd frontend && npm run dev)
make analyze         # run the agent on examples/sample_incident.json (FILE=... to override)
make eval            # agent vs baselines over data/eval/cases.jsonl
make lock            # refreeze requirements.lock after changing dependencies
make up / down       # Docker stack: ollama (+ model pull), laws, api, frontend (:8080) and SigNoz (:8085)
make laws            # download the IFAB PDF and build the official law corpus (git-ignored)
make docker-eval     # eval inside the stack (EVAL_ARGS="--split dev --models qwen2.5:7b")
make graph           # regenerate docs/graph/agent.mmd + agent.png from the code
make signoz-dashboard  # import observability/signoz/dashboards/*.json into SigNoz (:8085)
```

Everything runs through `.venv/bin/python`. Tests run fully offline: `FakeProvider` replaces
Ollama and `HashingEmbedder` replaces the sentence-transformers model.

### Tests

Markers are strict and follow the folder (`tests/conftest.py` adds them): `unit` for
`tests/unit`, `integration` for `tests/integration`. Mark anything needing live internet or a
running Ollama as `network`; CI deselects it. CI (`.github/workflows/ci.yml`) runs `make lint`,
`make coverage` (fails under 85%), `make frontend`, an API-types drift check and a docker
smoke test with the fake provider.

### Evaluation

Tune prompts and schemas on `--split dev` only; `test` is scored once per change set and the
report saved with `--save` to `data/eval/results/`. Never fix a test-set miss by editing the
prompt for that case. A new case needs `split`, `tags`, `expected_law_ids` and a `notes` line
that justifies the label with the law.

## Architecture

```
classify_incident -> gather_evidence -> retrieve_laws -> reason <-> critic -> finalize
```

- **Only `reason` calls the LLM.** Margins and checklists live in `rules/engine.py`; the
  critic (`critic/validator.py`) is plain Python. Keep it that way: a component that can
  hallucinate cannot verify one that does.
- **Every fact carries a `FactStatus`.** OBSERVED comes only from the incident input,
  INFERRED only from a deterministic tool, UNKNOWN marks missing data. The LLM never adds facts.
- **Ids are the grounding contract.** Prompts list evidence and laws as `id :: status :: text`
  (`agent/prompts.py`); the critic rejects any cited id that was not provided. `FakeProvider`
  parses the same format, so changing it means changing both.
- **Graceful degradation.** Missing Ollama/model falls back to `FakeProvider`, a missing
  embedding model to `HashingEmbedder`, missing faiss to numpy. Each fallback logs a warning.
- **Observability stays out of the nodes.** `agent/graph.py` wraps each node in a span and
  derives attributes from the state update it returns; LLM spans live in the provider and
  follow the OTel GenAI conventions. New span attributes go under `var_agent.*`.
- **The official law text is never committed.** The IFAB booklet may not be reproduced, so
  `retrieval/ifab.py` builds `data/laws/official/` locally from the pinned PDF. Tests use the
  curated paraphrases; the eval requires the official corpus.
- **Domain models double as API schemas** (`domain/models.py`); there is no DTO layer.

## Conventions

- Code, commits and docs in English. Conventional commits, one per section, on a
  `feat/`, `fix/`, `chore/` or `docs/` branch merged to `main` through a PR.
- No boilerplate docstrings or comments: write one only when it explains a non-obvious *why*,
  and keep it short.
- `line-length = 100`, black-formatted, `mypy --strict` over `src/var_agent`.
- Configuration comes from `VAR_AGENT_*` environment variables (`config.py`, `.env.example`).
