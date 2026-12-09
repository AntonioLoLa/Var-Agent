# 0005. Evaluate against baselines on a frozen test split

**Status:** accepted

## Context

"The agent got these examples right" says nothing without a reference point, and prompt
tuning against the same cases you report on overstates the result.

## Decision

- 57 hand-labelled cases, split into dev (22) for tuning and test (35) scored once per
  change set. Each case has tags (`clear`, `edge`, `rule_trap`, `text_only`, …), the
  expected law ids, and a note justifying the label with the law.
- Every run includes three baselines: majority class (fit on dev), random, and `rule_only`
  (the deterministic tools without an LLM).
- Metrics beyond accuracy: macro-F1, **wrong overturns** (intervening when it should not,
  the costly VAR error) separately from missed overturns, ECE, critic pass rate, citation
  recall, retrieval recall@4 and latency.
- Reports are saved as Markdown and JSON in `data/eval/results/`, with the dataset and
  prompt hashes.

## Consequences

- The comparison that matters is visible: `rule_only` scores 43% on test, the 7B agent
  74-77%, and the gap is mostly in `text_only` cases where only the description is given.
- 35 test cases is small, and GPU inference isn't deterministic: two runs with identical
  inputs differed on 5 cases. Differences of a few points are noise; the README reports
  both runs.
