"""Deterministic rule engine.

This module contains *no LLM calls*. Every function here is pure Python that
takes an `Incident` and returns `EvidenceItem`s with an explicit `FactStatus`.
This is the "Python does the math, the LLM does the reasoning" boundary
described in the project's core principles: offside margins, handball
checklists and DOGSO criteria are computed deterministically so the LLM never
has to (and never gets the chance to) hallucinate a distance or a rule count.

Each `evaluate_*` function is intentionally simple and independently unit
tested — a senior reviewer should be able to read one and audit the football
logic without touching any agent/LLM code.
"""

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
    """Lift the incident's raw observed facts into the evidence vocabulary.

    This is the only function that turns "incident input" into evidence —
    it never adds, removes, or reinterprets a fact.
    """

    return [
        EvidenceItem(
            source=EvidenceSource.INCIDENT_INPUT,
            status=fact.status,
            summary=f"{fact.key}: {fact.value}",
        )
        for fact in observed_facts
    ]


def evaluate_offside(incident: Incident) -> list[EvidenceItem]:
    """Compute the offside margin from tracking-style signals.

    Expects `signals`:
      - attacker_x: float — attacking player's x position (0-100 pitch grid)
      - second_last_defender_x: float — x position of the second-last
        defending player (usually the last outfield defender)
      - attack_direction: "increasing" | "decreasing" — whether the
        attacking team is moving towards x=100 or x=0
    """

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
    """Apply a simplified Law 12 handball checklist.

    Expects `signals` (booleans/strings, all optional — missing ones are
    reported as UNKNOWN rather than assumed):
      - deliberate: bool — deliberate touch of the ball with hand/arm
      - hand_position: "natural" | "above_shoulder" | "away_from_body" | "arm_extended_sideways"
      - ball_to_hand: bool — ball played onto the player's hand from very close range
      - scored_or_created_chance: bool — offense's hand/arm touch immediately preceded a goal/chance
    """

    evidence: list[EvidenceItem] = []
    signals = incident.signals

    # Each branch below is dispositive under Law 12 and short-circuits the rest —
    # this avoids emitting contradictory offense/no-offense evidence for the same touch.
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
    """Denying an Obvious Goal-Scoring Opportunity — the four IFAB criteria.

    Expects `signals`:
      - distance_to_goal: float (metres)
      - distance_to_ball: float (metres, defender to ball at moment of offense)
      - defenders_between_offense_and_goal: int (excluding the offending player)
      - direction_of_play_towards_goal: bool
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
    """Expects `signals`: carded_correct_player: bool — whether the player
    originally cautioned/sent off is the player who actually committed the
    offense. Straightforward on purpose: mistaken identity is a factual
    lookup (Law 3), not a judgment call."""

    if "carded_correct_player" not in incident.signals:
        return [_missing_signals_evidence("identity_check", {"carded_correct_player"})]

    correct = bool(incident.signals["carded_correct_player"])
    if correct:
        summary = "Identity check: correct player was carded — no mistaken identity"
    else:
        summary = "Identity check: mistaken identity confirmed — the carded player did not commit the offense"
    return [_tool_evidence(summary, FactStatus.INFERRED)]


def evaluate_serious_foul_play(incident: Incident) -> list[EvidenceItem]:
    """Expects `signals`: excessive_force: bool, endangers_safety: bool,
    contact_with_studs_or_high_boot: bool (all optional -> UNKNOWN if absent)."""

    keys = ["excessive_force", "endangers_safety", "contact_with_studs_or_high_boot"]
    present = [k for k in keys if k in incident.signals]
    if not present:
        return [_missing_signals_evidence("serious_foul_play_checklist", set(keys))]

    evidence: list[EvidenceItem] = []
    for k in present:
        if bool(incident.signals[k]):
            evidence.append(
                _tool_evidence(
                    f"Serious foul play checklist: {k.replace('_', ' ')} = true",
                    FactStatus.INFERRED,
                )
            )
    missing = set(keys) - set(present)
    if missing:
        evidence.append(_missing_signals_evidence("serious_foul_play_checklist", missing))
    return evidence


# Registry: which deterministic tool(s) apply to which incident subtype.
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
    """Entry point used by the agent's `gather_evidence` node.

    Combines the incident's own observed facts with whatever deterministic
    calculators apply to its subtype. This is what "the LLM orchestrates
    tools rather than doing the math" means in practice: by the time the LLM
    sees anything, all arithmetic/checklist work is already done.
    """

    items = observed_facts_to_evidence(incident.observed_facts)
    for tool in _SUBTYPE_TOOLS.get(incident.subtype, []):
        items.extend(tool(incident))
    return EvidenceBundle(items=items)
