"""Agent graph tests with the offline FakeProvider."""

from __future__ import annotations

import pytest

from var_agent.agent.graph import build_graph, run_agent
from var_agent.evaluation.dataset import load_eval_dataset
from var_agent.llm.fake_provider import FakeProvider
from var_agent.retrieval.retriever import LawRetriever

CASES = {c.case_id: c for c in load_eval_dataset()}


@pytest.mark.parametrize(
    "case_id",
    [
        "off_disallow_goal",
        "off_confirm_goal",
        "handball_deliberate_penalty",
        "dogso_red_upgrade",
        "dogso_confirm_yellow",
        "identity_mistake_correct",
    ],
)
def test_agent_matches_expected_outcome_with_fake_provider(retriever: LawRetriever, case_id: str):
    case = CASES[case_id]
    decision = run_agent(case.incident, retriever, FakeProvider(), max_revisions=2)
    assert decision.outcome == case.expected_outcome
    assert decision.critic_report.passed
    assert decision.incident_id == case.incident.incident_id


def test_agent_produces_a_full_trace(retriever: LawRetriever):
    case = CASES["off_disallow_goal"]
    decision = run_agent(case.incident, retriever, FakeProvider())
    node_names = [step.node for step in decision.trace]
    assert node_names == [
        "classify_incident",
        "gather_evidence",
        "retrieve_laws",
        "reason",
        "critic",
        "finalize",
    ]


def test_agent_grounds_every_evidence_item_used_in_decision(retriever: LawRetriever):
    case = CASES["handball_unnatural_penalty"]
    decision = run_agent(case.incident, retriever, FakeProvider())
    assert decision.evidence_used, "a decisive outcome must cite at least one evidence item"
    assert decision.law_references, "a decisive outcome must cite at least one law reference"
    for law in decision.law_references:
        assert law.snippet  # citation carries the actual retrieved text, not just an id


def test_agent_is_inconclusive_when_evidence_is_conservative(retriever: LawRetriever):
    case = CASES["sfp_inconclusive_no_signal"]
    decision = run_agent(case.incident, retriever, FakeProvider())
    assert decision.outcome.value == "inconclusive"


def test_graph_mermaid_lists_every_node(retriever):
    mermaid = build_graph(retriever, FakeProvider()).get_graph().draw_mermaid()
    for node in (
        "classify_incident",
        "gather_evidence",
        "retrieve_laws",
        "reason",
        "critic",
        "finalize",
    ):
        assert node in mermaid
