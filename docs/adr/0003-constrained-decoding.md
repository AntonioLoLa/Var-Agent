# 0003. Constrain the LLM's output with a per-incident JSON Schema

**Status:** accepted

## Context

With free-form JSON, 7B models returned outcomes that don't exist, evidence ids that were
never shown and malformed objects; the critic caught them, but each catch cost a revision.
On dev, `qwen2.5:7b` started at 36%.

## Decision

The JSON Schema goes to Ollama as `format`, which turns it into a decoding grammar, and it
is narrowed per incident: the `outcome` enum holds only the category's outcomes, and
`evidence_id` / `law_ids_cited` only the ids in this prompt. Field order puts the rationale,
`correct_decision` and `on_field_correct` before `outcome`, so the model reasons before it
commits. Temperature is 0.

## Consequences

- Invalid enums and hallucinated ids are impossible rather than caught afterwards. With the
  explicit procedure (ADR 0001) and the tools' detail in the prompt, dev went from 36% to
  91-95%.
- It ties the provider to backends that support grammar-constrained decoding. Ollama and
  llama.cpp do; others would need a fallback to validate-and-retry.
- Temperature 0 is not determinism: on a GPU, about 5 of 35 test cases change between runs
  (see ADR 0005).
