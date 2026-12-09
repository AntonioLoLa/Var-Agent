"""Builds and compiles the VAR Agent LangGraph.

Graph shape:

    classify_incident -> gather_evidence -> retrieve_laws -> reason -> critic
                                                                  ^        |
                                                                  |        v
                                                                  +---- (loop, up to max_revisions)
                                                                           |
                                                                           v
                                                                       finalize -> END

This is the orchestration layer: everything upstream of `reason` is
deterministic Python, `reason` is the single LLM call per attempt, and
`critic` is a second, independent deterministic verification pass with the
authority to send the agent back to `reason` with concrete feedback. This
loop is the "critic can reject unsupported reasoning" requirement from the
project brief, implemented as a real graph edge rather than a prompt
instruction.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from var_agent.agent.nodes import AgentRuntime
from var_agent.agent.state import AgentState, initial_state
from var_agent.domain.models import Decision, Incident
from var_agent.llm.base import LLMProvider
from var_agent.retrieval.retriever import LawRetriever


def build_graph(retriever: LawRetriever, llm: LLMProvider, max_revisions: int = 2):
    runtime = AgentRuntime(retriever=retriever, llm=llm, max_revisions=max_revisions)

    graph = StateGraph(AgentState)
    graph.add_node("classify_incident", runtime.classify_incident)
    graph.add_node("gather_evidence", runtime.gather_evidence)
    graph.add_node("retrieve_laws", runtime.retrieve_laws)
    graph.add_node("reason", runtime.reason)
    graph.add_node("critic", runtime.critic)
    graph.add_node("finalize", runtime.finalize)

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


def run_agent(incident: Incident, retriever: LawRetriever, llm: LLMProvider, max_revisions: int = 2) -> Decision:
    compiled = build_graph(retriever, llm, max_revisions=max_revisions)
    result = compiled.invoke(initial_state(incident))
    decision = result["final_decision"]
    assert decision is not None  # `finalize` always sets it before reaching END
    return decision
