# 0001. One LLM step inside a fixed LangGraph pipeline

**Status:** accepted

## Context

A VAR decision has a known procedure: identify the incident type, establish the facts,
find the law that applies, decide, check the decision. A free-running ReAct agent that picks
its own tools adds failure modes (wrong tool, skipped check, loops) without adding anything
the procedure doesn't already specify. Small local models are also weak at multi-step tool
calling.

## Decision

The pipeline is a LangGraph state machine with fixed nodes:
`classify_incident → gather_evidence → retrieve_laws → reason ⇄ critic → finalize`.
Only `reason` calls the LLM. Evidence comes from deterministic tools in `rules/engine.py`
(offside margin, handball and DOGSO checklists), and every fact carries a `FactStatus`:
OBSERVED from the input, INFERRED from a tool, UNKNOWN when missing. The LLM cites facts;
it never adds them.

## Consequences

- Every run takes the same path, so traces are comparable and the eval measures the
  reasoning step rather than tool selection.
- Adding an incident type means adding a deterministic tool and laws, not prompting the
  model to discover one.
- The agent can't handle an incident the graph wasn't designed for. That is intended: it
  should return `inconclusive` rather than improvise.
