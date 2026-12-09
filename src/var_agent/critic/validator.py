"""Deterministic critic.

Checks every cited evidence and law id against what the reasoning step was given. It is
not an LLM, so it cannot hallucinate itself.
"""

from __future__ import annotations

import re

from var_agent.domain.enums import DecisionOutcome, IncidentCategory, allowed_outcomes
from var_agent.domain.models import (
    CriticIssue,
    CriticReport,
    DraftReasoning,
    EvidenceBundle,
    LawReference,
)

_ID_LIKE = re.compile(r"\b(?:ev_[0-9a-f]{8,}|law\d+_[a-z_]+)\b")


def validate_draft(
    draft: DraftReasoning,
    evidence: EvidenceBundle,
    laws: list[LawReference],
    category: IncidentCategory | None = None,
) -> CriticReport:
    issues: list[CriticIssue] = []
    confirms = draft.outcome == DecisionOutcome.CONFIRM_ORIGINAL_DECISION
    overturns = draft.outcome.value.startswith("overturn_")
    if (draft.on_field_correct is True and overturns) or (
        draft.on_field_correct is False and confirms
    ):
        issues.append(
            CriticIssue(
                code="outcome_contradicts_on_field_assessment",
                message=(
                    f"on_field_correct={draft.on_field_correct} but the outcome is "
                    f"'{draft.outcome.value}'. If the referee was right, confirm the decision; "
                    "if not, choose the overturn that corrects it."
                ),
            )
        )
    if category is not None and draft.outcome not in allowed_outcomes(category):
        issues.append(
            CriticIssue(
                code="outcome_not_allowed_for_category",
                message=(
                    f"Outcome '{draft.outcome.value}' does not apply to a '{category.value}' review. "
                    f"Allowed: {[o.value for o in allowed_outcomes(category)]}."
                ),
            )
        )
    evidence_by_id = {e.evidence_id: e for e in evidence.items}
    law_ids = {law.law_id for law in laws}

    checked_claims = 0
    for fact in draft.claimed_facts:
        checked_claims += 1
        source = evidence_by_id.get(fact.evidence_id)
        if source is None:
            issues.append(
                CriticIssue(
                    code="unknown_evidence_id",
                    message=f"Claimed fact cites evidence_id '{fact.evidence_id}' which was never provided.",
                )
            )
            continue
        if fact.status != source.status:
            issues.append(
                CriticIssue(
                    code="status_mismatch",
                    message=(
                        f"Claimed fact for '{fact.evidence_id}' asserts status "
                        f"'{fact.status.value}' but the evidence is actually '{source.status.value}'."
                    ),
                )
            )

    checked_law_citations = 0
    for law_id in draft.law_ids_cited:
        checked_law_citations += 1
        if law_id not in law_ids:
            issues.append(
                CriticIssue(
                    code="unknown_law_id",
                    message=f"Cited law_id '{law_id}' was never retrieved for this incident.",
                )
            )

    cited_ids = {f.evidence_id for f in draft.claimed_facts} | {law.law_id for law in laws}
    for token in _ID_LIKE.findall(draft.rationale):
        if token not in cited_ids and token not in evidence_by_id and token not in law_ids:
            issues.append(
                CriticIssue(
                    code="rationale_references_unlisted_id",
                    message=f"Rationale mentions id '{token}' that is not among the claimed facts or cited laws.",
                )
            )

    if draft.outcome.value not in ("inconclusive",) and not draft.claimed_facts:
        issues.append(
            CriticIssue(
                code="unsupported_decision",
                message="A non-inconclusive outcome was reached with zero claimed facts backing it.",
                severity="error",
            )
        )

    if draft.outcome.value not in ("inconclusive",) and draft.confidence < 0.5:
        issues.append(
            CriticIssue(
                code="low_confidence_decisive_outcome",
                message=f"Outcome '{draft.outcome.value}' was reached with confidence {draft.confidence:.2f} < 0.5.",
                severity="warning",
            )
        )

    unknown_only = evidence.items and all(e.status.value == "unknown" for e in evidence.items)
    if unknown_only and draft.outcome.value not in ("inconclusive",):
        issues.append(
            CriticIssue(
                code="decision_on_unknown_only_evidence",
                message="All gathered evidence is UNKNOWN, but the outcome is not 'inconclusive'.",
                severity="error",
            )
        )

    return CriticReport(
        passed=not any(i.severity == "error" for i in issues),
        issues=issues,
        checked_claims=checked_claims,
        checked_law_citations=checked_law_citations,
    )


def format_feedback(report: CriticReport) -> str:
    lines = [f"- [{issue.severity}] {issue.code}: {issue.message}" for issue in report.issues]
    return "\n".join(lines)
