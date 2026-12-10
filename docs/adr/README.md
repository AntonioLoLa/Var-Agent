# Architecture decision records

Short records of the decisions that shape this project: the context, what was decided,
and what it costs. Newest last.

| # | Decision |
|---|---|
| [0001](0001-one-llm-step-in-a-fixed-graph.md) | One LLM step inside a fixed LangGraph pipeline |
| [0002](0002-deterministic-critic.md) | The critic is plain Python, not a second LLM |
| [0003](0003-constrained-decoding.md) | Constrain the LLM's output with a per-incident JSON Schema |
| [0004](0004-local-first.md) | Local-first: Ollama, local embeddings, offline tests |
| [0005](0005-evaluation-protocol.md) | Evaluate against baselines on a frozen test split |
| [0006](0006-opentelemetry-and-signoz.md) | OpenTelemetry to a self-hosted SigNoz; LangSmith optional |
| [0007](0007-frontend-container-typed-from-openapi.md) | A separate frontend container, typed from the OpenAPI spec |
| [0008](0008-official-laws-corpus.md) | Retrieve from the official Laws of the Game, built locally |
