"""Closed vocabularies shared by the rule engine and the LLM's structured output."""

from __future__ import annotations

from enum import Enum


class IncidentCategory(str, Enum):
    """The four situations VAR may review under the IFAB protocol."""

    GOAL = "goal"
    PENALTY_DECISION = "penalty_decision"
    DIRECT_RED_CARD = "direct_red_card"
    MISTAKEN_IDENTITY = "mistaken_identity"


class IncidentSubtype(str, Enum):
    """Selects the deterministic tools and law tags for an incident."""

    OFFSIDE = "offside"
    HANDBALL = "handball"
    FOUL_CHALLENGE = "foul_challenge"
    DOGSO = "denying_obvious_goalscoring_opportunity"
    SERIOUS_FOUL_PLAY = "serious_foul_play"
    VIOLENT_CONDUCT = "violent_conduct"
    BALL_OUT_OF_PLAY = "ball_out_of_play"
    HANDLING_BY_GOALKEEPER = "handling_by_goalkeeper"
    ENCROACHMENT = "encroachment"
    IDENTITY_MISTAKE = "identity_mistake"
    OTHER = "other"


class FactStatus(str, Enum):
    """Epistemic status of a fact.

    OBSERVED comes from the incident input, INFERRED from a deterministic tool and UNKNOWN
    marks missing evidence.
    """

    OBSERVED = "observed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class DecisionOutcome(str, Enum):

    CONFIRM_ORIGINAL_DECISION = "confirm_original_decision"
    OVERTURN_AWARD_GOAL = "overturn_award_goal"
    OVERTURN_DISALLOW_GOAL = "overturn_disallow_goal"
    OVERTURN_AWARD_PENALTY = "overturn_award_penalty"
    OVERTURN_CANCEL_PENALTY = "overturn_cancel_penalty"
    OVERTURN_UPGRADE_TO_RED = "overturn_upgrade_to_red"
    OVERTURN_DOWNGRADE_CARD = "overturn_downgrade_card"
    OVERTURN_CORRECT_IDENTITY = "overturn_correct_identity"
    NO_FURTHER_ACTION = "no_further_action"
    INCONCLUSIVE = "inconclusive"


class PlayerRole(str, Enum):
    ATTACKER = "attacker"
    DEFENDER = "defender"
    GOALKEEPER = "goalkeeper"


class EvidenceSource(str, Enum):

    INCIDENT_INPUT = "incident_input"
    DETERMINISTIC_TOOL = "deterministic_tool"
    LAW_RETRIEVAL = "law_retrieval"
