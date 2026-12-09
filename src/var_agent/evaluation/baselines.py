"""Baseline predictors the full agent is compared against in `run_eval.py`.

Each baseline is a plain function `Incident -> DecisionOutcome` — no class
hierarchy, since there is nothing polymorphic about them beyond that one
signature (avoids the "abstract BaseBaseline" over-engineering trap for
three simple functions).
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable
from typing import TYPE_CHECKING

from var_agent.domain.enums import DecisionOutcome
from var_agent.domain.models import Incident
from var_agent.rules.engine import run_deterministic_tools
from var_agent.rules.heuristics import heuristic_outcome

if TYPE_CHECKING:
    from var_agent.evaluation.dataset import EvalCase

Predictor = Callable[[Incident], DecisionOutcome]


def majority_class_baseline(cases: list[EvalCase]) -> Predictor:
    """Always predicts the most frequent expected_outcome in the dataset —
    the standard "dumbest reasonable" ML baseline."""

    majority = Counter(c.expected_outcome for c in cases).most_common(1)[0][0]
    return lambda _incident: majority


def random_baseline(outcomes: list[DecisionOutcome] | None = None, seed: int = 42) -> Predictor:
    rng = random.Random(seed)
    choices = outcomes or list(DecisionOutcome)

    def predict(_incident: Incident) -> DecisionOutcome:
        return rng.choice(choices)

    return predict


def rule_only_baseline(incident: Incident) -> DecisionOutcome:
    """Deterministic tools + keyword heuristic, with NO retrieval, NO LLM and
    NO critic verification. This isolates how much the LLM+RAG+critic layers
    actually add over pure Python rule-matching."""

    bundle = run_deterministic_tools(incident)
    summaries = [e.summary for e in bundle.items if e.status.value != "unknown"]
    outcome, _confidence = heuristic_outcome(summaries, incident.category)
    return outcome
