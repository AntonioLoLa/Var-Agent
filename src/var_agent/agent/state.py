"""LangGraph state definition.

A `TypedDict` (LangGraph's native state representation) rather than a
Pydantic model — LangGraph merges partial dict updates returned by each node
into this state, which is exactly the update-by-key semantics `TypedDict`
gives for free. The *contents* of the state are still fully-typed Pydantic
domain objects (`Incident`, `EvidenceBundle`, ...), so validation is never
lost — only the outer container is a dict, to match LangGraph's execution
model.
"""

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
