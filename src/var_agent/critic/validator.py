"""The critic: a deterministic verifier of the LLM's draft reasoning.

This is the "self-verification" step from the project brief. Deliberately
NOT another LLM call: hallucination control needs at least one layer that
cannot itself hallucinate. Every check below is a mechanical lookup against
the evidence/law ids that were actually handed to the reasoning step —
exactly the same grounding contract described in `agent/prompts.py`.

If the critic finds a blocking issue, the graph loops back to `reason` with
the issues appended as feedback (see `agent/graph.py`), up to
`settings.max_revisions` times, after which the agent finalizes with
`INCONCLUSIVE` rather than returning an ungrounded decision.
"""

from __future__ import annotations

import re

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
) -> CriticReport:
    issues: list[CriticIssue] = []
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

    report = CriticReport(
        passed=not any(i.severity == "error" for i in issues),
        issues=issues,
        checked_claims=checked_claims,
        checked_law_citations=checked_law_citations,
    )
    return report


def format_feedback(report: CriticReport) -> str:
    lines = [f"- [{issue.severity}] {issue.code}: {issue.message}" for issue in report.issues]
    return "\n".join(lines)
