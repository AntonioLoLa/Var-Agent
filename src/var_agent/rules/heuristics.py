"""Keyword heuristic shared by `FakeProvider` and the `rule_only` baseline.

Never used by the real reasoning path.
"""

from __future__ import annotations

from var_agent.domain.enums import DecisionOutcome, IncidentCategory

OFFENSE_MARKERS = (
    "unnaturally enlarges",
    "deliberate handling",
    "immediately before scoring",
    "beyond the second-last defender",
    "dogso_all_criteria_met",
    "excessive force = true",
    "endangers safety = true",
    "mistaken identity confirmed",
)
NO_OFFENSE_MARKERS = (
    "natural body silhouette",
    "level with or behind",
    "dogso_criteria_not_met",
    "not usually an offense",
    "correct player was carded",
    "no serious foul play indicator",
)

CATEGORY_TO_OVERTURN_OUTCOME: dict[str, DecisionOutcome] = {
    IncidentCategory.GOAL.value: DecisionOutcome.OVERTURN_DISALLOW_GOAL,
    IncidentCategory.PENALTY_DECISION.value: DecisionOutcome.OVERTURN_AWARD_PENALTY,
    IncidentCategory.DIRECT_RED_CARD.value: DecisionOutcome.OVERTURN_UPGRADE_TO_RED,
    IncidentCategory.MISTAKEN_IDENTITY.value: DecisionOutcome.OVERTURN_CORRECT_IDENTITY,
}


def heuristic_outcome(
    evidence_summaries: list[str], category: IncidentCategory
) -> tuple[DecisionOutcome, float]:
    joined = " | ".join(s.lower() for s in evidence_summaries)
    has_offense = any(marker in joined for marker in OFFENSE_MARKERS)
    has_no_offense = any(marker in joined for marker in NO_OFFENSE_MARKERS)

    if has_offense and not has_no_offense:
        return (
            CATEGORY_TO_OVERTURN_OUTCOME.get(category.value, DecisionOutcome.NO_FURTHER_ACTION),
            0.82,
        )
    if has_no_offense and not has_offense:
        return DecisionOutcome.CONFIRM_ORIGINAL_DECISION, 0.78
    if not evidence_summaries:
        return DecisionOutcome.INCONCLUSIVE, 0.2
    return DecisionOutcome.INCONCLUSIVE, 0.4
