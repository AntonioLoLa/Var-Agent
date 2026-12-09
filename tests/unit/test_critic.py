from __future__ import annotations

from var_agent.critic.validator import validate_draft
from var_agent.domain.enums import DecisionOutcome, EvidenceSource, FactStatus, IncidentCategory
from var_agent.domain.models import (
    ClaimedFact,
    DraftReasoning,
    EvidenceBundle,
    EvidenceItem,
    LawReference,
)


def _evidence(status: FactStatus = FactStatus.INFERRED) -> EvidenceBundle:
    return EvidenceBundle(
        items=[
            EvidenceItem(
                evidence_id="ev_real123456",
                source=EvidenceSource.DETERMINISTIC_TOOL,
                status=status,
                summary="offside margin computed",
            )
        ]
    )


def _laws() -> list[LawReference]:
    return [
        LawReference(law_id="law11_offside_offense", law_number="Law 11", title="t", snippet="s")
    ]


def test_valid_draft_passes():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL,
        confidence=0.9,
        claimed_facts=[
            ClaimedFact(statement="x", evidence_id="ev_real123456", status=FactStatus.INFERRED)
        ],
        law_ids_cited=["law11_offside_offense"],
        rationale="Grounded in ev_real123456 and law11_offside_offense.",
    )
    report = validate_draft(draft, _evidence(), _laws())
    assert report.passed
    assert not report.issues


def test_unknown_evidence_id_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL,
        confidence=0.9,
        claimed_facts=[
            ClaimedFact(statement="x", evidence_id="ev_fabricated", status=FactStatus.INFERRED)
        ],
        rationale="x",
    )
    report = validate_draft(draft, _evidence(), _laws())
    assert not report.passed
    assert any(i.code == "unknown_evidence_id" for i in report.issues)


def test_status_mismatch_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL,
        confidence=0.9,
        claimed_facts=[
            ClaimedFact(statement="x", evidence_id="ev_real123456", status=FactStatus.OBSERVED)
        ],
        rationale="x",
    )
    report = validate_draft(draft, _evidence(status=FactStatus.INFERRED), _laws())
    assert not report.passed
    assert any(i.code == "status_mismatch" for i in report.issues)


def test_unknown_law_id_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL,
        confidence=0.9,
        claimed_facts=[
            ClaimedFact(statement="x", evidence_id="ev_real123456", status=FactStatus.INFERRED)
        ],
        law_ids_cited=["law_not_retrieved"],
        rationale="x",
    )
    report = validate_draft(draft, _evidence(), _laws())
    assert not report.passed
    assert any(i.code == "unknown_law_id" for i in report.issues)


def test_decisive_outcome_with_no_claims_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL, confidence=0.9, rationale="just trust me"
    )
    report = validate_draft(draft, EvidenceBundle(), [])
    assert not report.passed
    assert any(i.code == "unsupported_decision" for i in report.issues)


def test_inconclusive_outcome_with_no_claims_is_allowed():
    draft = DraftReasoning(
        outcome=DecisionOutcome.INCONCLUSIVE, confidence=0.2, rationale="not enough evidence"
    )
    report = validate_draft(draft, EvidenceBundle(), [])
    assert report.passed


def test_low_confidence_decisive_outcome_is_a_warning_not_a_blocker():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL,
        confidence=0.3,
        claimed_facts=[
            ClaimedFact(statement="x", evidence_id="ev_real123456", status=FactStatus.INFERRED)
        ],
        rationale="x",
    )
    report = validate_draft(draft, _evidence(), _laws())
    assert report.passed  # warning only
    assert any(
        i.code == "low_confidence_decisive_outcome" and i.severity == "warning"
        for i in report.issues
    )


def test_decision_on_unknown_only_evidence_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_DISALLOW_GOAL, confidence=0.9, rationale="guessing"
    )
    unknown_bundle = _evidence(status=FactStatus.UNKNOWN)
    report = validate_draft(draft, unknown_bundle, [])
    assert not report.passed
    assert any(i.code == "decision_on_unknown_only_evidence" for i in report.issues)


def test_outcome_outside_the_category_is_blocking():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_AWARD_GOAL,
        confidence=0.9,
        claimed_facts=[],
        law_ids_cited=[],
        rationale="r",
    )
    report = validate_draft(draft, EvidenceBundle(), [], category=IncidentCategory.DIRECT_RED_CARD)
    assert not report.passed
    assert "outcome_not_allowed_for_category" in {i.code for i in report.issues}


def test_outcome_must_agree_with_on_field_assessment():
    draft = DraftReasoning(
        outcome=DecisionOutcome.OVERTURN_CANCEL_PENALTY,
        confidence=0.9,
        rationale="r",
        on_field_correct=True,
    )
    report = validate_draft(draft, EvidenceBundle(), [])
    assert "outcome_contradicts_on_field_assessment" in {i.code for i in report.issues}
    assert not report.passed
