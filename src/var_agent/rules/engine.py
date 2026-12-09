"""Deterministic evidence tools. No LLM calls: every margin and checklist is computed here."""

from __future__ import annotations

from collections.abc import Callable

from var_agent.domain.enums import EvidenceSource, FactStatus, IncidentSubtype
from var_agent.domain.models import EvidenceBundle, EvidenceItem, Incident, ObservedFact


def _tool_evidence(summary: str, status: FactStatus, detail: str | None = None) -> EvidenceItem:
    return EvidenceItem(
        source=EvidenceSource.DETERMINISTIC_TOOL,
        status=status,
        summary=summary,
        detail=detail,
    )


def _missing_signals_evidence(tool: str, missing: set[str]) -> EvidenceItem:
    return EvidenceItem(
        source=EvidenceSource.DETERMINISTIC_TOOL,
        status=FactStatus.UNKNOWN,
        summary=f"{tool}: cannot compute — missing input signal(s) {sorted(missing)}",
    )


def observed_facts_to_evidence(observed_facts: list[ObservedFact]) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            source=EvidenceSource.INCIDENT_INPUT,
            status=fact.status,
            summary=f"{fact.key}: {fact.value}",
        )
        for fact in observed_facts
    ]


def evaluate_offside(incident: Incident) -> list[EvidenceItem]:
    """Offside margin from `attacker_x`, `second_last_defender_x` and `attack_direction`."""
    required = {"attacker_x", "second_last_defender_x", "attack_direction"}
    missing = required - incident.signals.keys()
    if missing:
        return [_missing_signals_evidence("offside_calculator", missing)]

    attacker_x = float(incident.signals["attacker_x"])
    defender_x = float(incident.signals["second_last_defender_x"])
    direction = str(incident.signals["attack_direction"])

    if direction == "increasing":
        margin = attacker_x - defender_x
    elif direction == "decreasing":
        margin = defender_x - attacker_x
    else:
        return [
            _tool_evidence(
                f"offside_calculator: invalid attack_direction '{direction}'",
                FactStatus.UNKNOWN,
            )
        ]

    is_offside = margin > 0.0
    return [
        _tool_evidence(
            summary=(
                f"Offside margin computed as {margin:+.2f} pitch-units "
                f"({'beyond' if is_offside else 'level with or behind'} the second-last defender)"
            ),
            status=FactStatus.INFERRED,
            detail=(
                f"attacker_x={attacker_x}, second_last_defender_x={defender_x}, "
                f"attack_direction={direction}, is_offside={is_offside}"
            ),
        )
    ]


_HANDBALL_UNNATURAL_POSITIONS = {"above_shoulder", "away_from_body", "arm_extended_sideways"}


def evaluate_handball(incident: Incident) -> list[EvidenceItem]:
    """Simplified Law 12 checklist.

    Signals (all optional): `deliberate`, `hand_position`, `ball_to_hand`,
    `scored_or_created_chance`.
    """
    evidence: list[EvidenceItem] = []
    signals = incident.signals

    # Each offence branch is decisive under Law 12, so stop at the first one.
    if "deliberate" in signals and bool(signals["deliberate"]):
        evidence.append(
            _tool_evidence(
                "Handball checklist: deliberate handling of the ball is an offense regardless of position",
                FactStatus.INFERRED,
            )
        )
        return evidence

    if signals.get("scored_or_created_chance"):
        evidence.append(
            _tool_evidence(
                "Handball checklist: ball touched attacker's hand/arm immediately before scoring "
                "or creating a chance — offense under Law 12 even if accidental",
                FactStatus.INFERRED,
            )
        )
        return evidence

    if "hand_position" in signals:
        position = str(signals["hand_position"])
        if position in _HANDBALL_UNNATURAL_POSITIONS:
            evidence.append(
                _tool_evidence(
                    f"Handball checklist: arm position '{position}' unnaturally enlarges the body silhouette",
                    FactStatus.INFERRED,
                )
            )
            return evidence
        evidence.append(
            _tool_evidence(
                f"Handball checklist: arm position '{position}' is a natural body silhouette",
                FactStatus.INFERRED,
            )
        )

    if signals.get("ball_to_hand"):
        evidence.append(
            _tool_evidence(
                "Handball checklist: ball played onto the hand from very close range by another "
                "player — not usually an offense (Law 12 exception)",
                FactStatus.INFERRED,
            )
        )

    if not evidence:
        evidence.append(_missing_signals_evidence("handball_checklist", {"hand_position"}))

    return evidence


def evaluate_dogso(incident: Incident) -> list[EvidenceItem]:
    """The four IFAB DOGSO criteria.

    Signals: `distance_to_goal`, `distance_to_ball`, `defenders_between_offense_and_goal`,
    `direction_of_play_towards_goal`.
    """
    required = {
        "distance_to_goal",
        "distance_to_ball",
        "defenders_between_offense_and_goal",
        "direction_of_play_towards_goal",
    }
    missing = required - incident.signals.keys()
    if missing:
        return [_missing_signals_evidence("dogso_checklist", missing)]

    distance_to_goal = float(incident.signals["distance_to_goal"])
    distance_to_ball = float(incident.signals["distance_to_ball"])
    defenders_between = int(incident.signals["defenders_between_offense_and_goal"])
    towards_goal = bool(incident.signals["direction_of_play_towards_goal"])

    criteria_met = {
        "close_to_goal": distance_to_goal <= 30.0,
        "close_to_ball": distance_to_ball <= 3.0,
        "few_defenders": defenders_between <= 1,
        "moving_towards_goal": towards_goal,
    }
    all_met = all(criteria_met.values())
    met_str = ", ".join(f"{k}={v}" for k, v in criteria_met.items())

    return [
        _tool_evidence(
            summary=(
                f"DOGSO checklist: {'dogso_all_criteria_met' if all_met else 'dogso_criteria_not_met'}"
            ),
            status=FactStatus.INFERRED,
            detail=met_str,
        )
    ]


def evaluate_identity(incident: Incident) -> list[EvidenceItem]:
    """Law 3 identity check from `carded_correct_player`."""
    if "carded_correct_player" not in incident.signals:
        return [_missing_signals_evidence("identity_check", {"carded_correct_player"})]

    correct = bool(incident.signals["carded_correct_player"])
    if correct:
        summary = "Identity check: correct player was carded — no mistaken identity"
    else:
        summary = "Identity check: mistaken identity confirmed — the carded player did not commit the offense"
    return [_tool_evidence(summary, FactStatus.INFERRED)]


def evaluate_serious_foul_play(incident: Incident) -> list[EvidenceItem]:
    """Serious foul play checklist.

    Signals (all optional): `excessive_force`, `endangers_safety`,
    `contact_with_studs_or_high_boot`.
    """
    keys = ["excessive_force", "endangers_safety", "contact_with_studs_or_high_boot"]
    present = [k for k in keys if k in incident.signals]
    if not present:
        return [_missing_signals_evidence("serious_foul_play_checklist", set(keys))]

    evidence = [
        _tool_evidence(
            f"Serious foul play checklist: {k.replace('_', ' ')} = true", FactStatus.INFERRED
        )
        for k in present
        if bool(incident.signals[k])
    ]
    if not evidence:
        evidence.append(
            _tool_evidence(
                "Serious foul play checklist: no serious foul play indicator present "
                f"({', '.join(k.replace('_', ' ') for k in present)} all false)",
                FactStatus.INFERRED,
            )
        )
    missing = set(keys) - set(present)
    if missing:
        evidence.append(_missing_signals_evidence("serious_foul_play_checklist", missing))
    return evidence


_SUBTYPE_TOOLS: dict[IncidentSubtype, list[Callable[[Incident], list[EvidenceItem]]]] = {
    IncidentSubtype.OFFSIDE: [evaluate_offside],
    IncidentSubtype.HANDBALL: [evaluate_handball],
    IncidentSubtype.HANDLING_BY_GOALKEEPER: [evaluate_handball],
    IncidentSubtype.DOGSO: [evaluate_dogso],
    IncidentSubtype.SERIOUS_FOUL_PLAY: [evaluate_serious_foul_play],
    IncidentSubtype.VIOLENT_CONDUCT: [evaluate_serious_foul_play],
    IncidentSubtype.IDENTITY_MISTAKE: [evaluate_identity],
}


def run_deterministic_tools(incident: Incident) -> EvidenceBundle:
    items = observed_facts_to_evidence(incident.observed_facts)
    for tool in _SUBTYPE_TOOLS.get(incident.subtype, []):
        items.extend(tool(incident))
    return EvidenceBundle(items=items)
