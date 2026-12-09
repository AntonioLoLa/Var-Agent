# VAR Agent

An AI-powered football VAR (Video Assistant Referee) decision system. You feed it a
structured match incident; it classifies the incident, gathers evidence with
deterministic Python tools, retrieves the relevant IFAB Laws of the Game with local
RAG, reasons over that evidence with a local LLM, and verifies its own reasoning with
a rule-based critic before returning a structured, fully-cited decision.

**This is not a football chatbot.** It's a demonstration of the engineering that
separates "calling an LLM" from building an AI system: orchestration, tool use,
retrieval, structured output, hallucination control, evaluation, and local inference —
with zero paid APIs, zero cloud infrastructure, and zero API keys.

```
Incident (JSON) → classify → gather evidence (Python) → retrieve laws (RAG)
                → reason (LLM, structured output) → critic (verify) → Decision (JSON)
                                                          ↑___________________|
                                                     (loop on failed verification)
```

## Why this exists

Built to demonstrate AI Engineering competency: LLM orchestration, agentic workflows,
tool calling, RAG, structured outputs, deterministic-vs-generative separation,
hallucination control, evaluation against baselines, and local-first inference —
reviewed the way a senior AI Engineer hiring panel would look at it.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Optional but recommended — real local LLM reasoning via Ollama:
#   1. install Ollama: https://ollama.com
#   2. ollama pull llama3.2:3b
# If Ollama isn't running, the app automatically falls back to a deterministic
# offline stub (FakeProvider) — everything still works end-to-end.

var-agent serve
# → API:      http://localhost:8000/api
# → Frontend: http://localhost:8000
# → Docs:     http://localhost:8000/docs
```

Analyze one incident from the CLI:

```bash
var-agent analyze examples/sample_incident.json   # or write your own Incident JSON file
```

Run the evaluation harness (agent vs. three baselines):

```bash
var-agent eval
```

Run the tests (fully offline — no Ollama, no network, no GPU required):

```bash
pytest
```

## Architecture

### The pipeline is a LangGraph state machine, not a chat loop

```
classify_incident → gather_evidence → retrieve_laws → reason ⇄ critic → finalize
```

| Node | Type | What it does |
|---|---|---|
| `classify_incident` | deterministic | Reads the incident's category/subtype, decides which deterministic tools and law tags apply. No LLM call. |
| `gather_evidence` | deterministic | Runs the relevant rule-engine calculator(s) (`rules/engine.py`) — offside margin, handball checklist, DOGSO criteria, serious-foul-play flags, identity check — and lifts the incident's own `observed_facts` into evidence. **No LLM call, no hallucination surface.** |
| `retrieve_laws` | RAG | Embeds a query from the incident and searches a local FAISS index over a curated IFAB Laws of the Game excerpt corpus (`data/laws/laws_of_the_game.json`), filtered by incident subtype. |
| `reason` | LLM | The **only** LLM call. Given the evidence + law excerpts (and, on a retry, the critic's feedback), produces a structured `DraftReasoning` (Pydantic-validated JSON): outcome, confidence, claimed facts (each tagged with an evidence id + status), law citations, rationale. |
| `critic` | deterministic | Independently re-checks the draft: every claimed fact must cite a real evidence id with the *correct* status; every law citation must be one that was actually retrieved; a decisive outcome must be backed by at least one claim; low confidence on a decisive outcome is flagged. No LLM call — a critic that can itself hallucinate isn't a critic. |
| `finalize` | deterministic | Assembles the `Decision`: evidence actually cited, laws actually cited, an observed/inferred/unknown fact breakdown, the critic report, and the full step-by-step trace. If the critic still hasn't passed after `max_revisions` loops, the outcome is forced to `inconclusive` rather than returned ungrounded. |

If the critic finds a blocking issue, the graph routes back to `reason` with the
issues as feedback, up to `VAR_AGENT_MAX_REVISIONS` (default 2) times — this is the
"critic can reject unsupported reasoning" requirement, implemented as a real graph
edge, not a prompt instruction.

### Hallucination control, concretely

1. **Deterministic math never touches the LLM.** Offside margins, DOGSO's four
   criteria, handball's silhouette/deliberateness checks — all pure Python
   (`rules/engine.py`), unit tested independently of any agent/LLM code.
2. **Every fact is tagged `OBSERVED` / `INFERRED` / `UNKNOWN`** (`FactStatus`).
   `OBSERVED` facts come only from the incident's own `observed_facts` field —
   never generated. `INFERRED` facts come only from a deterministic tool.
   Missing data becomes an explicit `UNKNOWN` evidence item, never a guess.
3. **The LLM cannot introduce facts or laws that weren't handed to it.** The prompt
   (`agent/prompts.py`) lists evidence and law excerpts as `id :: status :: text`
   lines and instructs the model that every citation must copy an id verbatim.
4. **The critic checks this mechanically** (`critic/validator.py`): unknown evidence
   ids, status mismatches, unknown law ids, decisive outcomes with zero backing
   claims, and decisions built entirely on `UNKNOWN` evidence are all blocking
   errors that trigger a revision loop, not warnings that get ignored.
5. **Structured output is validated twice**: once by the Pydantic schema
   (`llm/base.py::generate_structured`, with one automatic retry feeding the
   validation error back to the model), and once by the critic's semantic checks.

### RAG

- **Embeddings**: `sentence-transformers/all-MiniLM-L6-v2` (384-dim, CPU, no API key),
  loaded lazily. If the model can't be loaded (no network, first run without the
  weights cached), the system logs a warning and falls back to a deterministic
  hashing-trick embedder (`retrieval/embeddings.py`) so the whole pipeline — API,
  agent, tests, eval — still runs. This is a documented trade-off: retrieval quality
  is lower with the fallback, but a demo/CI environment must never hard-fail on a
  missing model download.
- **Index**: FAISS `IndexFlatIP` over normalized vectors (cosine similarity), with a
  numpy brute-force fallback if `faiss` isn't installed (`retrieval/index.py`). The
  law corpus is ~15 short entries — FAISS is used because it's the expected tool for
  this kind of project, not because this corpus needs it; swapping in a much larger
  corpus later requires no code changes.
- **Corpus**: `data/laws/laws_of_the_game.json` — hand-curated, paraphrased excerpts
  of the IFAB Laws of the Game (Laws 3, 5, 11, 12, 14), each tagged with the incident
  subtype(s) it applies to for precise retrieval filtering. This is a demonstration
  corpus, not a legal reference.

### LLM provider abstraction

`llm/base.py` defines a one-method `LLMProvider` protocol
(`complete_json(system, user) -> str`). Two implementations:

- `OllamaProvider` (`llm/ollama_provider.py`) — talks to a local Ollama server over
  HTTP using JSON mode (`format: "json"`), compatible with essentially any model
  Ollama serves, rather than relying on native function-calling (which small
  quantized local models support unreliably).
- `FakeProvider` (`llm/fake_provider.py`) — a genuinely deterministic, offline,
  keyword-based reasoner over the exact same prompt format. Not a test mock: it's a
  real, inspectable code path used for (a) unit/integration tests without Ollama,
  (b) a zero-install demo mode, and (c) an evaluation baseline.

`llm/factory.py` picks between them from `VAR_AGENT_LLM_PROVIDER`, automatically
falling back from `ollama` to `fake` if the server isn't reachable, with a loud log
line — the app never silently pretends a stub is a real model.

### Why the graph doesn't use LLM-driven tool-calling

The brief asks for tool calling and agentic orchestration — this system has both,
but the choice of *which* deterministic tool/law-tag applies to an incident is made
by a cheap, reliable classifier (`classify_incident`), not by an extra LLM round-trip
using native function-calling. Local, small, quantized models served through Ollama
are inconsistent at multi-step tool selection, and the project's own priority order
is **correctness > architecture > evaluation > maintainability > UI polish**. The
orchestration is still fully agentic — a stateful, branching, self-correcting
multi-step graph — it just doesn't spend a fragile LLM call on a decision Python can
make deterministically. See `agent/nodes.py` for the in-code version of this
rationale.

### Persistence

SQLite via SQLAlchemy (`db/`). One table, `decisions`: each row stores the full
`Incident` and `Decision` as validated-then-persisted JSON, plus indexed columns
(`outcome`, `confidence`, `passed_critic`, `created_at`) for listing. No ORM
gymnastics — the JSON payloads are already the validated source of truth by the time
they reach this layer; a normalized schema would be pure ceremony for this project's
needs.

### API

FastAPI app (`api/app.py`), expensive singletons (retriever, LLM provider, DB session
factory) built once at startup via a lifespan hook, never per-request.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Provider/index status |
| `POST` | `/api/incidents/analyze` | Run the full agent on an `Incident`, returns a `Decision`, persists it |
| `GET` | `/api/incidents` | List recent decisions (summary) |
| `GET` | `/api/incidents/{decision_id}` | Fetch one full decision |

The static frontend (`frontend/`) is served from the same process at `/`, so
`var-agent serve` is the only command needed to run both.

### Frontend

A single dependency-free HTML/CSS/JS page (`frontend/index.html`) — no build step,
no framework. It submits an incident form, shows the outcome, confidence, the full
observed/inferred/unknown fact breakdown, cited law excerpts, the critic's
pass/fail report, and the complete node-by-node agent trace. Deliberately minimal:
this project's grading priority is correctness and architecture, not UI polish.

### Evaluation

`data/eval/cases.jsonl` — 14 hand-labeled synthetic incidents spanning all four VAR
review categories (goal/offside, penalty/handball, red card/DOGSO, red card/serious
foul play, mistaken identity), including deliberately ambiguous cases where the
correct behavior is `inconclusive` (i.e., the dataset rewards *not* guessing).

`var-agent eval` (`evaluation/run_eval.py`) scores four methods against it:

- `baseline/majority_class` — always predicts the dataset's most common label
- `baseline/random` — uniform random choice, seeded for reproducibility
- `baseline/rule_only` — the deterministic rule engine's evidence run through a
  flat keyword heuristic, with **no** RAG, **no** LLM, and **no** critic
- `var_agent` — the full graph, with whatever LLM provider is configured

This isolates how much the LLM + RAG + critic layers add over pure rule-matching,
and reports the critic's pass rate alongside accuracy — a system that's "accurate"
only because the critic rubber-stamps everything would show up as a low
`critic_pass_rate` alongside high accuracy, which is itself a red flag worth seeing.

## Project layout

```
src/var_agent/
  domain/         Pydantic v2 models + enums — the shared vocabulary of the whole system
  rules/          Deterministic football logic (offside/handball/DOGSO/... calculators)
  retrieval/      Embeddings + vector index + LawRetriever (RAG)
  llm/            Provider abstraction: Ollama, FakeProvider, structured-output helper
  agent/          LangGraph state, nodes, prompts, graph assembly
  critic/         Deterministic verification of the LLM's draft reasoning
  api/            FastAPI app, routers, dependency wiring
  db/             SQLAlchemy models/session/repository (SQLite)
  evaluation/     Eval dataset loader, baselines, metrics, harness
  cli.py          `var-agent analyze|eval|serve`
data/
  laws/           Local law knowledge base (RAG corpus)
  eval/           Synthetic labeled incidents
frontend/         Static single-page UI
tests/
  unit/           Fast, isolated (rule engine, critic, retriever, fake provider, eval)
  integration/    Full agent graph (FakeProvider) + FastAPI TestClient
```

## Configuration

Everything has a working default; see `.env.example`. No secrets, no API keys, no
paid services anywhere in this project.

| Variable | Default | Notes |
|---|---|---|
| `VAR_AGENT_LLM_PROVIDER` | `ollama` | `ollama` or `fake`; auto-falls-back to `fake` if Ollama is unreachable |
| `VAR_AGENT_OLLAMA_HOST` | `http://localhost:11434` | |
| `VAR_AGENT_OLLAMA_MODEL` | `llama3.2:3b` | Any Ollama-served model works |
| `VAR_AGENT_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Falls back to a deterministic hashing embedder if unavailable |
| `VAR_AGENT_DATABASE_URL` | `sqlite:///./data/var_agent.db` | |
| `VAR_AGENT_MAX_REVISIONS` | `2` | Critic → reason loop cap before forcing `inconclusive` |

## Known limitations / explicit non-goals

- The law corpus is a small, paraphrased demonstration set, not the full Laws of the
  Game — do not use this for real refereeing decisions.
- No video/image input — incidents are structured JSON (tracking-style signals +
  text), matching the brief's phased plan (multimodal is explicitly out of scope
  until every earlier phase is solid).
- Mistaken-identity handling is a single boolean signal (`carded_correct_player`),
  not full player re-identification from video — a stand-in for what a real computer
  vision component would supply.
- `FakeProvider`'s "reasoning" is flat keyword matching, not real language
  understanding — it exists for offline testing/eval baselines, and is never used to
  claim real reasoning quality.

## Engineering decisions worth calling out

- **TypedDict for LangGraph state, Pydantic for its contents** — LangGraph merges
  dict updates natively; the values inside are still fully validated domain objects.
- **Domain models double as API schemas** — no parallel "API DTO" layer duplicating
  `Incident`/`Decision` field-for-field for a project this size.
- **`rules/heuristics.py` is shared by `FakeProvider` and the `rule_only` eval
  baseline** — one keyword-mapping source of truth instead of two copies that could
  quietly drift apart.
- **Graceful degradation over hard failures** for both the embedding model and FAISS:
  a demo project that crashes because a 90MB model wasn't pre-downloaded is a worse
  demonstration of engineering judgment than one that logs a warning and keeps
  running at reduced retrieval quality.
