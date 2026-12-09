from __future__ import annotations

from var_agent.domain.enums import DecisionOutcome, IncidentCategory
from var_agent.domain.models import Incident
from var_agent.evaluation.baselines import (
    majority_class_baseline,
    random_baseline,
    rule_only_baseline,
)
from var_agent.evaluation.dataset import EvalCase, load_eval_dataset
from var_agent.evaluation.metrics import score


def test_eval_dataset_loads_and_validates():
    cases = load_eval_dataset()
    assert len(cases) >= 10
    assert len({c.case_id for c in cases}) == len(cases)  # case ids are unique


def test_majority_class_baseline_predicts_constant_most_common_label():
    cases = load_eval_dataset()
    predict = majority_class_baseline(cases)
    predictions = {predict(c.incident) for c in cases}
    assert len(predictions) == 1


def test_random_baseline_is_seed_deterministic():
    cases = load_eval_dataset()
    a = [random_baseline(seed=7)(c.incident) for c in cases]
    b = [random_baseline(seed=7)(c.incident) for c in cases]
    assert a == b


def test_rule_only_baseline_gets_the_clear_offside_case_right():
    cases = {c.case_id: c for c in load_eval_dataset()}
    case = cases["off_disallow_goal"]
    assert (
        rule_only_baseline(case.incident)
        == DecisionOutcome.OVERTURN_DISALLOW_GOAL
        == case.expected_outcome
    )


def test_rule_only_baseline_respects_conservative_inconclusive_case():
    cases = {c.case_id: c for c in load_eval_dataset()}
    case = cases["sfp_inconclusive_no_signal"]
    assert (
        rule_only_baseline(case.incident) == DecisionOutcome.INCONCLUSIVE == case.expected_outcome
    )


def test_score_computes_accuracy():
    incident = Incident(
        match_minute=1,
        category=IncidentCategory.GOAL,
        description="d",
        on_field_decision="goal awarded",
    )
    cases = [
        EvalCase(
            case_id="a",
            incident=incident,
            expected_outcome=DecisionOutcome.CONFIRM_ORIGINAL_DECISION,
        ),
        EvalCase(case_id="b", incident=incident, expected_outcome=DecisionOutcome.INCONCLUSIVE),
    ]
    result = score(
        cases,
        "test",
        [DecisionOutcome.CONFIRM_ORIGINAL_DECISION, DecisionOutcome.CONFIRM_ORIGINAL_DECISION],
    )
    assert result.correct == 1
    assert result.accuracy == 0.5
