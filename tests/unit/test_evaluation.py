from __future__ import annotations

import pytest

from var_agent.domain.enums import DecisionOutcome, IncidentCategory
from var_agent.domain.models import Incident
from var_agent.evaluation.baselines import (
    majority_class_baseline,
    random_baseline,
    rule_only_baseline,
)
from var_agent.evaluation.dataset import EvalCase, load_eval_dataset
from var_agent.evaluation.metrics import (
    CaseResult,
    expected_calibration_error,
    macro_f1,
    retrieval_recall,
    summarize,
)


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


def _case(case_id: str, expected: DecisionOutcome, **kwargs) -> EvalCase:
    incident = Incident(
        match_minute=1,
        category=IncidentCategory.GOAL,
        description="d",
        on_field_decision="goal awarded",
    )
    return EvalCase(case_id=case_id, incident=incident, expected_outcome=expected, **kwargs)


CONFIRM = DecisionOutcome.CONFIRM_ORIGINAL_DECISION
DISALLOW = DecisionOutcome.OVERTURN_DISALLOW_GOAL


def test_dataset_split_filter():
    dev = load_eval_dataset(split="dev")
    test = load_eval_dataset(split="test")
    assert dev and test
    assert {c.split for c in dev} == {"dev"}
    assert len(dev) + len(test) == len(load_eval_dataset())


def test_summarize_separates_wrong_and_missed_overturns():
    results = [
        CaseResult(case=_case("a", CONFIRM), predicted=DISALLOW),
        CaseResult(case=_case("b", CONFIRM), predicted=CONFIRM),
        CaseResult(case=_case("c", DISALLOW), predicted=CONFIRM),
        CaseResult(case=_case("d", DISALLOW), predicted=DISALLOW),
    ]
    summary = summarize("m", results)
    assert summary.accuracy == 0.5
    assert summary.wrong_overturn_rate == 0.5
    assert summary.missed_overturn_rate == 0.5


def test_summarize_counts_errors_as_misses():
    results = [CaseResult(case=_case("a", CONFIRM), predicted=None, error="boom")]
    summary = summarize("m", results)
    assert summary.accuracy == 0.0
    assert summary.error_rate == 1.0


def test_summarize_groups_accuracy_by_tag():
    results = [
        CaseResult(case=_case("a", CONFIRM, tags=["edge"]), predicted=CONFIRM),
        CaseResult(case=_case("b", CONFIRM, tags=["edge", "rule_trap"]), predicted=DISALLOW),
    ]
    assert summarize("m", results).by_tag == {"edge": (1, 2), "rule_trap": (0, 1)}


def test_macro_f1_perfect_and_constant_predictor():
    truth = [CONFIRM, CONFIRM, DISALLOW, DISALLOW]
    assert macro_f1(truth, truth) == 1.0
    assert macro_f1(truth, [CONFIRM] * 4) == pytest.approx((2 / 3 + 0) / 2)


def test_ece_is_zero_when_confidence_matches_accuracy():
    assert expected_calibration_error([1.0, 1.0], [True, True]) == 0.0
    assert expected_calibration_error([0.9, 0.9], [False, False]) == pytest.approx(0.9)


def test_retrieval_recall_ignores_cases_without_expected_laws():
    cases = [
        _case("a", CONFIRM, expected_law_ids=["x", "y"]),
        _case("b", CONFIRM),
    ]
    assert retrieval_recall(cases, [["x", "z"], []]) == 0.5
