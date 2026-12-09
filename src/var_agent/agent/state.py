"""Graph state: a TypedDict so LangGraph can merge partial updates; values are Pydantic models."""

from __future__ import annotations

from typing import TypedDict

from var_agent.domain.models import (
    AgentStep,
    CriticReport,
    Decision,
    DraftReasoning,
    EvidenceBundle,
    Incident,
    LawReference,
)


class AgentState(TypedDict, total=False):
    incident: Incident
    evidence: EvidenceBundle
    laws: list[LawReference]
    draft: DraftReasoning | None
    critic_report: CriticReport | None
    revision_count: int
    trace: list[AgentStep]
    final_decision: Decision | None


def initial_state(incident: Incident) -> AgentState:
    return AgentState(
        incident=incident,
        evidence=EvidenceBundle(),
        laws=[],
        draft=None,
        critic_report=None,
        revision_count=0,
        trace=[],
        final_decision=None,
    )
