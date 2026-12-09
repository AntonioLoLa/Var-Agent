# 0006. OpenTelemetry to a self-hosted SigNoz; LangSmith optional

**Status:** accepted

## Context

An agent run crosses an HTTP request, six graph nodes, a retriever, an LLM call and a
database write. Debugging a wrong decision needs all of that in one trace, and it should
stay local like everything else (ADR 0004).

## Decision

- OpenTelemetry for traces, metrics and logs, exported over OTLP to SigNoz, which runs in
  the compose stack.
- One span per agent run and per node, created by a wrapper in `agent/graph.py` from the
  state update each node returns, so nodes contain no tracing code. LLM spans follow the
  OTel GenAI semantic conventions (model, input and output tokens).
- Logs carry `trace_id` and `span_id`; responses carry `X-Trace-Id`, and the UI links to
  the trace.
- LangSmith is opt-in (`LANGSMITH_TRACING=true`) for prompt-level debugging, since it sends
  prompts to a hosted service.

## Consequences

- Vendor-neutral instrumentation: switching backend means changing the endpoint.
- SigNoz adds ClickHouse and ZooKeeper (about 4 GB of RAM) to `make up`. The api doesn't
  depend on it, and with no endpoint set nothing is exported.
