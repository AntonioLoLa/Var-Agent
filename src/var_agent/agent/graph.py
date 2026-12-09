"""Agent graph: classify -> evidence -> laws -> reason <-> critic -> finalize.

The critic can send the draft back to `reason` up to `max_revisions` times.
"""

from __future__ import annotations

import time
from typing import Any, Protocol

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from var_agent.agent.nodes import AgentRuntime
from var_agent.agent.state import AgentState, initial_state
from var_agent.domain.models import Decision, Incident
from var_agent.llm.base import LLMProvider
from var_agent.observability import (
    critic_issues_counter,
    decision_duration,
    decisions_counter,
    tracer,
)
from var_agent.retrieval.retriever import LawRetriever


class Node(Protocol):
    def __call__(self, state: AgentState) -> dict[str, Any]: ...


def _record_update(span: Any, update: dict[str, Any]) -> None:
    if (evidence := update.get("evidence")) is not None:
        span.set_attribute("var_agent.evidence.count", len(evidence.items))
        for status in ("observed", "inferred", "unknown"):
            count = sum(e.status.value == status for e in evidence.items)
            span.set_attribute(f"var_agent.evidence.{status}", count)
    if (laws := update.get("laws")) is not None:
        span.set_attribute("var_agent.laws.retrieved", [law.law_id for law in laws])
    if (draft := update.get("draft")) is not None:
        span.set_attribute("var_agent.draft.outcome", draft.outcome.value)
        span.set_attribute("var_agent.draft.confidence", draft.confidence)
        span.set_attribute("var_agent.revision", update.get("revision_count", 0))
    if (report := update.get("critic_report")) is not None:
        span.set_attribute("var_agent.critic.passed", report.passed)
        span.set_attribute("var_agent.critic.issues", [i.code for i in report.issues])
        for issue in report.issues:
            critic_issues_counter.add(1, {"code": issue.code, "severity": issue.severity})


def _traced(name: str, node: Node) -> Node:
    def run(state: AgentState) -> dict[str, Any]:
        with tracer.start_as_current_span(f"agent.{name}") as span:
            update = node(state)
            _record_update(span, update)
            return update

    return run


def build_graph(
    retriever: LawRetriever, llm: LLMProvider, max_revisions: int = 2
) -> CompiledStateGraph:  # type: ignore[type-arg]
    runtime = AgentRuntime(retriever=retriever, llm=llm, max_revisions=max_revisions)

    graph = StateGraph(AgentState)
    graph.add_node("classify_incident", _traced("classify_incident", runtime.classify_incident))
    graph.add_node("gather_evidence", _traced("gather_evidence", runtime.gather_evidence))
    graph.add_node("retrieve_laws", _traced("retrieve_laws", runtime.retrieve_laws))
    graph.add_node("reason", _traced("reason", runtime.reason))
    graph.add_node("critic", _traced("critic", runtime.critic))
    graph.add_node("finalize", _traced("finalize", runtime.finalize))

    graph.set_entry_point("classify_incident")
    graph.add_edge("classify_incident", "gather_evidence")
    graph.add_edge("gather_evidence", "retrieve_laws")
    graph.add_edge("retrieve_laws", "reason")
    graph.add_edge("reason", "critic")
    graph.add_conditional_edges(
        "critic",
        runtime.route_after_critic,
        {"reason": "reason", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)

    return graph.compile()


def run_agent(
    incident: Incident, retriever: LawRetriever, llm: LLMProvider, max_revisions: int = 2
) -> Decision:
    compiled = build_graph(retriever, llm, max_revisions=max_revisions)
    with tracer.start_as_current_span("var_agent.decide") as span:
        span.set_attribute("var_agent.incident.id", incident.incident_id)
        span.set_attribute("var_agent.incident.category", incident.category.value)
        span.set_attribute("var_agent.incident.subtype", incident.subtype.value)
        start = time.perf_counter()
        result = compiled.invoke(initial_state(incident))
        decision = result["final_decision"]
        if not isinstance(decision, Decision):
            raise RuntimeError("agent finished without a decision")

        attributes = {
            "outcome": decision.outcome.value,
            "category": incident.category.value,
            "critic_passed": decision.critic_report.passed,
        }
        decisions_counter.add(1, attributes)
        decision_duration.record(time.perf_counter() - start, attributes)
        span.set_attribute("var_agent.decision.outcome", decision.outcome.value)
        span.set_attribute("var_agent.decision.confidence", decision.confidence)
        span.set_attribute("var_agent.decision.revisions", decision.revisions)
        span.set_attribute("var_agent.critic.passed", decision.critic_report.passed)
    return decision
