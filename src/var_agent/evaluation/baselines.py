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

    majority = Counter(c.expected_outcome for c in cases).most_common(1)[0][0]
    return lambda _incident: majority


def random_baseline(outcomes: list[DecisionOutcome] | None = None, seed: int = 42) -> Predictor:
    rng = random.Random(seed)
    choices = outcomes or list(DecisionOutcome)

    def predict(_incident: Incident) -> DecisionOutcome:
        return rng.choice(choices)

    return predict


def rule_only_baseline(incident: Incident) -> DecisionOutcome:
    """Deterministic tools plus keyword heuristic, without RAG, LLM or critic."""

    bundle = run_deterministic_tools(incident)
    summaries = [e.summary for e in bundle.items if e.status.value != "unknown"]
    outcome, _confidence = heuristic_outcome(summaries, incident.category)
    return outcome
