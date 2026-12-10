# VAR Agent

[![CI](https://github.com/AntonioLoLa/Var-Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AntonioLoLa/Var-Agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](pyproject.toml)
[![Vue 3](https://img.shields.io/badge/vue-3-42b883.svg)](frontend/package.json)
[![LLM: local Ollama](https://img.shields.io/badge/LLM-local%20Ollama-black.svg)](docs/adr/0004-local-first.md)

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

**Reading the official IFAB Laws of the Game 2026/27, the agent (`qwen2.5:7b`, local) gets 77%
of the held-out test incidents right, against 43% for the same deterministic tools without an
LLM.** How it gets there, and where it fails, is below and in the
[architecture decision records](docs/adr/).

![A clear offside reviewed in the UI: the pitch with both offside lines, and the verdict](docs/img/ui-analyze.png)

## Why this exists

A VAR decision is a good test for an LLM system: the facts are partly measurable (where the
attacker was), partly judgement (was the arm in an unnatural position), and the rules are
written down. That makes it possible to give each job to the component that can do it
reliably, to check the model's answer against what it was given, and to measure the whole
thing against baselines that use no LLM at all.

## Quickstart

Everything runs in Docker. With an NVIDIA GPU, Ollama uses it automatically.

```bash
make up      # ollama + model pull + official laws + api + frontend + SigNoz, waits until
             # healthy (the first run pulls ~7 GB of models and the 23 MB IFAB PDF)
# → UI:       http://localhost:8080
# → API docs: http://localhost:8000/docs
# → SigNoz:   http://localhost:8085

make docker-eval                              # held-out test split, both models, report saved
make docker-eval EVAL_ARGS="--split dev"      # any `var-agent eval` options
make graph                                    # regenerate docs/graph/agent.mmd and agent.png
make down
```

For development (Python 3.12 and [uv](https://docs.astral.sh/uv/)):

```bash
make setup   # virtualenv + pinned dependencies (CPU-only PyTorch)
make test    # fully offline: no Ollama, no network, no GPU
make lint    # ruff + black + mypy --strict
make frontend  # UI: npm ci, vue-tsc, vitest, vite build (Node 22)
make help    # every command
```

## Example

`make analyze` runs the agent on [`examples/sample_incident.json`](examples/sample_incident.json):

```json
{
  "match_minute": 63,
  "category": "goal",
  "subtype": "offside",
  "description": "Striker runs through and scores from a defence-splitting pass.",
  "on_field_decision": "goal awarded",
  "signals": { "attacker_x": 87.5, "second_last_defender_x": 85.0, "attack_direction": "increasing" }
}
```

The `Decision` it returns, trimmed:

```json
{
  "outcome": "overturn_disallow_goal",
  "confidence": 1.0,
  "evidence_used": [{
    "evidence_id": "ev_440641a916bc",
    "source": "deterministic_tool",
    "status": "inferred",
    "summary": "Offside margin computed as +2.50 pitch-units (beyond the second-last defender)"
  }],
  "law_references": [
    { "law_id": "law11_offside_offence_1", "law_number": "Law 11", "title": "Offside — Offside offence (1/3)", "page": 109 },
    { "law_id": "law11_offences_and_sanctions_1", "law_number": "Law 11", "title": "Offside — Offences and sanctions (1/2)", "page": 111 }
  ],
  "critic_report": { "passed": true, "issues": [], "checked_claims": 2, "checked_law_citations": 2 },
  "revisions": 0,
  "rationale": "…",
  "trace": ["…one entry per graph node…"]
}
```

The margin comes from the rule engine, not the model; the model only decides what it means
under Law 11, and the critic checks that every id it cites was one it was given. `law_references`
holds the sections it cited, out of the six retrieved, with their page in the IFAB booklet.

## Architecture

### The pipeline is a LangGraph state machine, not a chat loop

```mermaid
flowchart LR
    classify_incident --> gather_evidence --> retrieve_laws --> reason
    reason --> critic
    critic -. rejected .-> reason
    critic -. passed or out of revisions .-> finalize
    style reason fill:#ffc61a,stroke:#13201a,color:#13201a
```

Only the yellow node calls the LLM. `make graph` regenerates the graph from the code into
[`docs/graph/`](docs/graph/), so the exported version can't drift from the implementation.

| Node | Type | What it does |
|---|---|---|
| `classify_incident` | deterministic | Reads the incident's category/subtype, decides which deterministic tools and law tags apply. No LLM call. |
| `gather_evidence` | deterministic | Runs the relevant rule-engine calculator(s) (`rules/engine.py`) — offside margin, handball checklist, DOGSO criteria, serious-foul-play flags, identity check — and lifts the incident's own `observed_facts` into evidence. **No LLM call, no hallucination surface.** |
| `retrieve_laws` | RAG | Embeds a query from the incident and ranks the sections of the official IFAB Laws of the Game that apply to its subtype, keeping the top 6. |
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

### RAG over the official Laws of the Game

The law text comes from the IFAB's own PDF, not from summaries. The booklet says it "may not be
reproduced or translated in whole or in part" without the IFAB's permission, so the repository
holds the code that builds the corpus, never the text: `make up` (or `make laws`) downloads the
2026/27 edition and builds it locally into `data/laws/official/`, which git ignores.

- **Ingestion** (`retrieval/ifab.py`): the download is pinned by sha256, so a new edition fails
  loudly instead of shifting page ranges. `pypdf` extracts Laws 3, 5, 9, 11, 12 and 14 and the
  VAR protocol; running headers, page numbers, cover pages and illustration labels are dropped,
  and lines are reflowed into paragraphs with one bullet per line.
- **Chunking follows the structure of the Laws**, not a character count: one chunk per numbered
  section ("11.2 Offside offence"), per listed sub-heading ("Handling the ball", "Denying a goal
  or an obvious goal-scoring opportunity", the four reviewable VAR categories) and per
  introduction, which holds rules such as when a penalty kick is awarded. Sections over 1,400
  characters are split on paragraph boundaries, and a list always stays with the sentence that
  introduces it. Tables that do not survive extraction are left out. The result is 84 chunks,
  each with a stable id (`law12_handling_1`), its title and its page in the booklet.
- **Tags**: each incident subtype maps to the chunks that rule on it, by id prefix (`offside` →
  Law 11, VAR "goal/no goal" and the VAR principles). The VAR principles, which allow a change
  only for a "clear and obvious error", are tagged for every subtype.
- **Retrieval** ranks the whole corpus and filters by tag before keeping the top 6, so a
  relevant section never falls below a top-k cut-off taken before filtering.
- **What the switch found**: the paraphrased corpus used before stated handball exceptions
  ("arm close to the body", "supporting a fall") that the 2026/27 text no longer spells out;
  it now leaves them to whether the arm position is "justifiable by the player's body
  movement". Three eval cases were relabelled to cite that wording.
- **Fallback**: without the official corpus the system uses `data/laws/laws_of_the_game.json`,
  21 short paraphrases, and says so in `/api/health`, the UI and the logs. Tests use it so they
  run offline; the eval refuses it.
- **Embeddings**: `sentence-transformers/all-MiniLM-L6-v2` (384-dim, CPU, no API key),
  loaded lazily. If the model can't be loaded (no network, first run without the
  weights cached), the system logs a warning and falls back to a deterministic
  hashing-trick embedder (`retrieval/embeddings.py`) so the whole pipeline — API,
  agent, tests, eval — still runs. This is a documented trade-off: retrieval quality
  is lower with the fallback, but a demo/CI environment must never hard-fail on a
  missing model download.
- **Index**: FAISS `IndexFlatIP` over normalized vectors (cosine similarity), with a
  numpy brute-force fallback if `faiss` isn't installed (`retrieval/index.py`). The
  corpus has 84 chunks, so brute force would do; FAISS keeps the same code working for the
  whole booklet.
- **Context window**: Ollama truncates a prompt longer than its context without an error, so
  the provider sets `num_ctx` (8,192 tokens) and logs a warning if a prompt fills it.

### LLM provider abstraction

`llm/base.py` defines a one-method `LLMProvider` protocol
(`complete_json(system, user, json_schema) -> str`). Two implementations:

- `OllamaProvider` (`llm/ollama_provider.py`) — talks to Ollama over HTTP and passes the
  JSON Schema as `format`, so decoding is constrained to it (temperature 0). This works
  with any model Ollama serves, unlike native function-calling, which small quantized
  local models support unreliably.
- `FakeProvider` (`llm/fake_provider.py`) — a genuinely deterministic, offline,
  keyword-based reasoner over the exact same prompt format. Not a test mock: it's a
  real, inspectable code path used for (a) unit/integration tests without Ollama,
  (b) a zero-install demo mode, and (c) an evaluation baseline.

`llm/factory.py` picks between them from `VAR_AGENT_LLM_PROVIDER`, automatically
falling back from `ollama` to `fake` if the server isn't reachable, with a loud log
line — the app never silently pretends a stub is a real model.

### Why the graph doesn't use LLM-driven tool-calling

The system calls tools, but the choice of *which* deterministic tool and law tag apply to
an incident is made by a cheap, reliable classifier (`classify_incident`), not by an extra
LLM round-trip using native function-calling. Small quantized models served through Ollama
are inconsistent at multi-step tool selection, and the category of an incident already
determines the tools. The graph is still stateful, branching and self-correcting; it just
doesn't spend a fragile LLM call on a decision Python can make. The reasoning is recorded in
[ADR 0001](docs/adr/0001-one-llm-step-in-a-fixed-graph.md).

### Observability

`make up` also starts [SigNoz](https://signoz.io) (ClickHouse, ZooKeeper and its OpenTelemetry
collector, about 4 GB of RAM). The api, the CLI and the eval export traces, metrics and logs
over OTLP (`observability.py`); the api does not depend on SigNoz, so it starts at once.

- **UI:** http://localhost:8085, `admin@var-agent.dev` / `VarAgent-Dev-2026!` (development
  defaults, set in `.env`). `make signoz-dashboard` imports the dashboard kept as code in
  `observability/signoz/dashboards/`.
- **Traces:** one span per agent run (`var_agent.decide`, with outcome, confidence and
  revisions), one per graph node (evidence counts, retrieved laws, critic result and issue
  codes) and one per LLM call following the OTel GenAI conventions (`gen_ai.request.model`,
  input and output tokens). FastAPI, httpx and SQLAlchemy are auto-instrumented.
- **Metrics:** `var_agent.decisions` (by outcome, category and critic result),
  `var_agent.decision.duration`, `var_agent.critic.issues` (by code),
  `gen_ai.client.token.usage` and `gen_ai.client.operation.duration`.
- **Logs:** `<time> <LEVEL> <logger> trace_id=<32 hex> span_id=<16 hex> <message>`, also
  shipped to SigNoz, so a log line leads to its trace and back.

![SigNoz dashboard](docs/img/signoz-dashboard.png)

![One decision traced end to end](docs/img/signoz-trace.png)

**LangSmith (optional).** Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env` and
run `make up`: LangGraph traces the graph and `OllamaProvider.complete_json` is a LangSmith
`llm` run tagged with the model. Off by default and in tests. It sends prompts to LangSmith's
cloud, so use it only with synthetic data; SigNoz keeps everything local.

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
| `GET` | `/api/examples` | The labelled eval incidents, used as examples by the UI |
| `GET` | `/api/eval/latest?split=test` | Latest saved eval report (`make docker-eval` writes it) |

Every response carries an `X-Trace-Id` header, the OpenTelemetry trace of that request.
The spec is exported to [`docs/openapi.json`](docs/openapi.json) by `make openapi`, and a
test fails when it drifts from the code. Fields with a default are marked required in
responses, so the generated client types match what the API actually returns.

### Frontend

Vue 3 + TypeScript + Vite in its own container: nginx serves the build and proxies `/api`
to the api service, so the browser sees one origin. The API types are generated from
`docs/openapi.json` (`openapi-typescript`), so a backend change that breaks the UI fails
`vue-tsc`.

- **Review:** pick one of the 57 labelled incidents, filtered by category, or edit its JSON,
  and run the review. Shows the incident with its signals (offside lines drawn on a pitch),
  the verdict and confidence, whether it matches the label, the route through the graph with
  the node-by-node trace, the evidence grouped by fact status, the laws cited, the critic
  report and a link to the trace in SigNoz.
- **History:** every stored decision, each opening its full report.
- **Evaluation:** the latest saved report for dev or test: headline tiles, accuracy and
  wrong-overturn charts against the baselines, accuracy by case tag, all metrics, and the
  misses of each method.

![The evaluation page: the agent against three baselines on the held-out test set](docs/img/ui-evaluation.png)

### Evaluation

`data/eval/cases.jsonl` holds 57 hand-labelled synthetic incidents, split into **dev (22)**,
used to tune prompts, and **test (35)**, scored once at the end. Each case has tags so the
report shows *where* a method fails:

| tag | what it tests |
|---|---|
| `clear` | the deterministic signal settles it |
| `edge` | level offside, 0.1-unit margins, attacks towards x=0, ball on the line |
| `on_field_direction` | the referee was already right, or wrong in the other direction |
| `rule_trap` | law exceptions a keyword heuristic misses: passive offside, deliberate play reset, DOGSO in the box with an attempt to play the ball |
| `text_only` | the evidence is only in observed facts, with no numeric signals |
| `conflicting` | contradictory evidence: no clear and obvious error, so the decision stands |
| `missing_data` | the right answer is `inconclusive` |

`var-agent eval` scores three baselines (majority class fitted on dev, seeded random, and
`rule_only`: rule engine + keyword heuristic, no LLM, RAG or critic) and the agent with each
model passed in `--models`. Beyond accuracy and macro-F1 it reports **wrong overturns**
(VAR intervening when it shouldn't, the costliest error) separately from **missed
overturns**, confidence calibration (ECE), critic pass rate, revisions, law retrieval
recall, citation recall and latency. An unavailable model or a missing official corpus makes
the eval fail instead of falling back, so a report always names the model and the law text it
measured.

#### Results (held-out test, 35 cases)

Official IFAB text, run `20261210-1955-test`:

| method | accuracy | macro-F1 | wrong overturn | missed overturn | ECE | law recall@6 | p50 latency |
|---|---|---|---|---|---|---|---|
| majority class | 37% | 0.06 | 0% | 100% | - | - | - |
| rule_only | 43% | 0.23 | 18% | 61% | - | - | - |
| agent, `llama3.2:3b` | 43% | 0.45 | 53% | 39% | 0.47 | 97% | 3.1 s |
| **agent, `qwen2.5:7b`** | **77%** | **0.67** | 6% | **17%** | 0.28 | 97% | 4.8 s |

Against the paraphrased corpus (runs `20261209-2016-test` and `20261209-2117-test`, recall@4
91%), `qwen2.5:7b` scored 77% and 74% with 6% and 0% wrong overturns but missed 28-39% of the
overturns it should have made; with the official text it misses 17%. The longer law text
costs about 1.4 s per decision. Temperature 0 does not make Ollama deterministic on a GPU: two
runs with the same inputs differed on 5 of 35 cases, so differences of a few points are noise
at this sample size. The gap to the baselines is not.

On `text_only` cases the 7B agent gets 16/19 against 3/19 for `rule_only`: that is what the
LLM adds. Full reports, per tag and per miss, are in
[`data/eval/results/`](data/eval/results/).

What moved the needle (measured on dev, `qwen2.5:7b`: 36% → 91%, 95% on a later run):

1. **Constrained decoding.** The JSON Schema goes to Ollama as a grammar, narrowed per
   incident: the outcome enum only holds the category's outcomes, and `evidence_id` /
   `law_ids_cited` only the ids actually provided. Invalid enums and hallucinated ids
   become impossible instead of being caught afterwards.
2. **An explicit procedure.** Tool evidence is authoritative; work out the correct decision,
   then compare it with the on-field one. The model writes its rationale,
   `correct_decision` and `on_field_correct` before the outcome, and the critic rejects an
   outcome that contradicts that assessment.
3. **Showing the tools' detail**, not just their one-line summary.

### Tests and CI

`make test` runs the whole suite offline: `FakeProvider` stands in for Ollama and the
hashing embedder for the sentence-transformers model, so no network, GPU or model download is
needed. CI ([`ci.yml`](.github/workflows/ci.yml)) runs ruff, black and `mypy --strict`, the
tests with coverage (fails under 85%), the UI typecheck, tests and build, a check that the
generated API types match `docs/openapi.json`, and a smoke test of the Docker images.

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
  cli.py          `var-agent analyze|eval|laws|graph|openapi|serve`
data/
  laws/           Curated fallback corpus; official/ is built locally and git-ignored
  eval/           Synthetic labeled incidents
frontend/         Vue 3 + TypeScript UI (Vite build served by nginx)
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
| `VAR_AGENT_OLLAMA_MODEL` | `qwen2.5:7b` | Best model in the eval; any Ollama-served model works |
| `VAR_AGENT_OLLAMA_NUM_CTX` | `8192` | Context window; Ollama truncates longer prompts silently |
| `VAR_AGENT_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Falls back to a deterministic hashing embedder if unavailable |
| `VAR_AGENT_LAW_CORPUS` | `auto` | `official`, `curated` or `auto` (official when built) |
| `VAR_AGENT_RETRIEVAL_TOP_K` | `6` | Law sections passed to the LLM |
| `VAR_AGENT_DATABASE_URL` | `sqlite:///./data/var_agent.db` | |
| `VAR_AGENT_MAX_REVISIONS` | `2` | Critic → reason loop cap before forcing `inconclusive` |

## Known limitations / explicit non-goals

- The corpus covers the Laws that the incident types need (3, 5, 9, 11, 12, 14 and the VAR
  protocol), not the whole booklet, and its illustrations are lost in extraction. This is
  decision support for a demo, not a tool for real refereeing decisions.
- No video or image input: incidents are structured JSON (tracking-style signals and
  text). Vision would come on top of the same pipeline, not instead of it.
- Mistaken-identity handling is a single boolean signal (`carded_correct_player`),
  not full player re-identification from video — a stand-in for what a real computer
  vision component would supply.
- `FakeProvider`'s "reasoning" is flat keyword matching, not real language
  understanding — it exists for offline testing/eval baselines, and is never used to
  claim real reasoning quality.
- The eval set is small (57 cases, labelled by one person) and synthetic: differences of
  one or two cases are noise. It measures reasoning over structured evidence, not vision.
- The 7B agent sometimes **overrides the deterministic offside tool** (a +0.10 margin read
  as onside), **mixes up the direction of a card change** (three test misses ask to upgrade a
  red card that should be downgraded) and is **overconfident** (mean confidence 0.93 at 77%
  accuracy). Next steps: a critic check that the outcome agrees with decisive tool verdicts
  and with the on-field call, and calibrating confidence on dev instead of trusting the
  model's number.
- **Not deterministic.** Temperature 0 does not make Ollama deterministic on a GPU: two test
  runs with the same prompt, data and model differed on 5 of 35 cases (77% vs 74%). Even the
  sample offside above sometimes comes back as "confirm" with confidence 1.0; the critic
  passes it because the draft is grounded, just wrong. That is the case for the
  tool-agreement check listed above.
- `llama3.2:3b` does not hold the procedure: it is listed to show the effect of model
  size, not as a usable configuration.

## Engineering decisions worth calling out

The main ones have their own records in [`docs/adr/`](docs/adr/): one LLM step in a fixed
graph, a deterministic critic, constrained decoding, local-first, the evaluation protocol,
observability, the typed frontend, and the official law corpus. Smaller ones:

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
