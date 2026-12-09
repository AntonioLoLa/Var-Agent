# 0002. The critic is plain Python, not a second LLM

**Status:** accepted

## Context

The draft from the LLM can cite evidence that wasn't provided, invent laws, pick an outcome
that doesn't exist for the category, or contradict its own assessment of the on-field call.
An LLM-as-judge would share the failure mode it is meant to catch, and it would make the
check itself non-deterministic.

## Decision

`critic/validator.py` checks the draft against what the prompt actually contained:

- every cited evidence id and law id was provided (the ids are the grounding contract,
  rendered as `id :: status :: text` in `agent/prompts.py`);
- the outcome is allowed for the incident's category;
- the outcome agrees with the model's own `correct_decision` and `on_field_correct`.

An error sends the draft back to `reason` with the issues listed, up to
`VAR_AGENT_MAX_REVISIONS`; after that the decision is forced to `inconclusive`.

## Consequences

- The check is cheap, exact, and testable without a model.
- It verifies grounding and consistency, not football judgement: a well-formed, grounded
  draft that reads the evidence wrongly passes. The eval measures that part.
