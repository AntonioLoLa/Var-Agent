from __future__ import annotations

from var_agent.domain.enums import FactStatus, IncidentCategory, IncidentSubtype
from var_agent.domain.models import Incident, ObservedFact
from var_agent.rules.engine import (
    evaluate_dogso,
    evaluate_handball,
    evaluate_identity,
    evaluate_offside,
    evaluate_serious_foul_play,
    run_deterministic_tools,
)


def _incident(subtype: IncidentSubtype, signals: dict, **overrides) -> Incident:
    defaults = {
        "match_minute": 10,
        "category": IncidentCategory.GOAL,
        "subtype": subtype,
        "description": "incident",
        "on_field_decision": "decision",
        "signals": signals,
    }
    defaults.update(overrides)
    return Incident(**defaults)


class TestOffside:
    def test_attacker_beyond_defender_is_offside(self):
        incident = _incident(
            IncidentSubtype.OFFSIDE,
            {"attacker_x": 87.5, "second_last_defender_x": 85.0, "attack_direction": "increasing"},
        )
        [ev] = evaluate_offside(incident)
        assert ev.status == FactStatus.INFERRED
        assert "beyond the second-last defender" in ev.summary
        assert "is_offside=True" in ev.detail

    def test_attacker_behind_defender_is_not_offside(self):
        incident = _incident(
            IncidentSubtype.OFFSIDE,
            {"attacker_x": 80.0, "second_last_defender_x": 82.0, "attack_direction": "increasing"},
        )
        [ev] = evaluate_offside(incident)
        assert "level with or behind" in ev.summary
        assert "is_offside=False" in ev.detail

    def test_decreasing_direction_is_handled_symmetrically(self):
        incident = _incident(
            IncidentSubtype.OFFSIDE,
            {"attacker_x": 12.0, "second_last_defender_x": 15.0, "attack_direction": "decreasing"},
        )
        [ev] = evaluate_offside(incident)
        assert "beyond the second-last defender" in ev.summary

    def test_missing_signals_yield_unknown(self):
        incident = _incident(IncidentSubtype.OFFSIDE, {"attacker_x": 1.0})
        [ev] = evaluate_offside(incident)
        assert ev.status == FactStatus.UNKNOWN


class TestHandball:
    def test_deliberate_is_dispositive_offense(self):
        incident = _incident(
            IncidentSubtype.HANDBALL, {"deliberate": True, "hand_position": "natural"}
        )
        evidence = evaluate_handball(incident)
        assert len(evidence) == 1
        assert "deliberate handling" in evidence[0].summary

    def test_natural_position_is_no_offense(self):
        incident = _incident(IncidentSubtype.HANDBALL, {"hand_position": "natural"})
        evidence = evaluate_handball(incident)
        assert any("natural body silhouette" in e.summary for e in evidence)
        assert not any("unnaturally" in e.summary for e in evidence)

    def test_unnatural_position_is_offense(self):
        incident = _incident(IncidentSubtype.HANDBALL, {"hand_position": "above_shoulder"})
        evidence = evaluate_handball(incident)
        assert any("unnaturally enlarges" in e.summary for e in evidence)

    def test_ball_to_hand_close_range_is_exception(self):
        incident = _incident(IncidentSubtype.HANDBALL, {"ball_to_hand": True})
        evidence = evaluate_handball(incident)
        assert any("not usually an offense" in e.summary for e in evidence)

    def test_immediate_goal_touch_overrides_everything(self):
        incident = _incident(
            IncidentSubtype.HANDBALL, {"scored_or_created_chance": True, "hand_position": "natural"}
        )
        evidence = evaluate_handball(incident)
        assert len(evidence) == 1
        assert "immediately before scoring" in evidence[0].summary

    def test_no_signals_yields_unknown(self):
        incident = _incident(IncidentSubtype.HANDBALL, {})
        evidence = evaluate_handball(incident)
        assert len(evidence) == 1
        assert evidence[0].status == FactStatus.UNKNOWN


class TestDogso:
    def test_all_criteria_met(self):
        incident = _incident(
            IncidentSubtype.DOGSO,
            {
                "distance_to_goal": 15.0,
                "distance_to_ball": 1.5,
                "defenders_between_offense_and_goal": 0,
                "direction_of_play_towards_goal": True,
            },
        )
        [ev] = evaluate_dogso(incident)
        assert "dogso_all_criteria_met" in ev.summary

    def test_not_all_criteria_met(self):
        incident = _incident(
            IncidentSubtype.DOGSO,
            {
                "distance_to_goal": 40.0,
                "distance_to_ball": 1.0,
                "defenders_between_offense_and_goal": 3,
                "direction_of_play_towards_goal": True,
            },
        )
        [ev] = evaluate_dogso(incident)
        assert "dogso_criteria_not_met" in ev.summary

    def test_missing_signal_is_unknown(self):
        incident = _incident(IncidentSubtype.DOGSO, {"distance_to_goal": 1.0})
        [ev] = evaluate_dogso(incident)
        assert ev.status == FactStatus.UNKNOWN


def test_serious_foul_play_reports_only_true_flags():
    incident = _incident(
        IncidentSubtype.SERIOUS_FOUL_PLAY,
        {
            "excessive_force": True,
            "endangers_safety": False,
            "contact_with_studs_or_high_boot": False,
        },
    )
    evidence = evaluate_serious_foul_play(incident)
    assert len(evidence) == 1
    assert "excessive force = true" in evidence[0].summary


def test_serious_foul_play_reports_absent_indicators():
    incident = _incident(
        IncidentSubtype.SERIOUS_FOUL_PLAY,
        {
            "excessive_force": False,
            "endangers_safety": False,
            "contact_with_studs_or_high_boot": False,
        },
    )
    [ev] = evaluate_serious_foul_play(incident)
    assert ev.status == FactStatus.INFERRED
    assert "no serious foul play indicator" in ev.summary


def test_identity_check_flags_mistake():
    incident = _incident(IncidentSubtype.IDENTITY_MISTAKE, {"carded_correct_player": False})
    [ev] = evaluate_identity(incident)
    assert "mistaken identity confirmed" in ev.summary


def test_identity_check_confirms_correct_player():
    incident = _incident(IncidentSubtype.IDENTITY_MISTAKE, {"carded_correct_player": True})
    [ev] = evaluate_identity(incident)
    assert "correct player was carded" in ev.summary


def test_run_deterministic_tools_combines_observed_facts_and_tool_output():
    incident = _incident(
        IncidentSubtype.OFFSIDE,
        {"attacker_x": 90.0, "second_last_defender_x": 80.0, "attack_direction": "increasing"},
    )
    incident.observed_facts.append(
        ObservedFact(key="assistant_flag", value="raised", status=FactStatus.OBSERVED)
    )
    bundle = run_deterministic_tools(incident)
    assert len(bundle.items) == 2
    assert any(e.status == FactStatus.OBSERVED for e in bundle.items)
    assert any(e.status == FactStatus.INFERRED for e in bundle.items)
