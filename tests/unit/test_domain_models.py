from __future__ import annotations

import pytest
from pydantic import ValidationError

from var_agent.domain.enums import FactStatus, IncidentCategory
from var_agent.domain.models import CriticReport, Decision, Incident


def _minimal_incident(**overrides) -> Incident:
    defaults = {
        "match_minute": 10,
        "category": IncidentCategory.GOAL,
        "description": "A shot is scored.",
        "on_field_decision": "goal awarded",
    }
    defaults.update(overrides)
    return Incident(**defaults)


def test_incident_rejects_blank_description():
    with pytest.raises(ValidationError):
        _minimal_incident(description="   ")


def test_incident_rejects_out_of_range_minute():
    with pytest.raises(ValidationError):
        _minimal_incident(match_minute=999)


def test_decision_requires_confidence_between_0_and_1():
    incident = _minimal_incident()
    with pytest.raises(ValidationError):
        Decision(
            incident_id=incident.incident_id,
            outcome="confirm_original_decision",
            confidence=1.5,
            rationale="x",
            critic_report=CriticReport(passed=True),
        )


def test_fact_status_enum_values_are_stable():
    # Regression guard: these values are persisted to SQLite and referenced by
    # the critic's status-mismatch check — renaming one silently breaks both.
    assert {s.value for s in FactStatus} == {"observed", "inferred", "unknown"}
