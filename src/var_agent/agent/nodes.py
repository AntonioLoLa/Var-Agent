"""Node implementations for the VAR Agent LangGraph.

Design decision (documented in the README's "Architecture decisions"
section): incident classification deterministically selects which
deterministic tools and which law-corpus tags apply, rather than having the
LLM decide which tool to call via native function-calling. Local, small,
quantized models served through Ollama are unreliable at multi-step tool
selection — and the project brief ranks *correctness above architecture
purity*. The orchestration is still fully agentic (a stateful multi-step
graph with branching and a self-correction loop), it is just that "which
tools does this incident need" is resolved by a cheap deterministic
classifier instead of an extra, failure-prone LLM round trip.

Each node is a bound method on `AgentRuntime` so the LLM provider and
retriever are dependency-injected once (see `agent/graph.py`), rather than
constructed inside the graph — this is what makes the graph trivially
testable with a `FakeProvider`.
"""

from __future__ import annotations

from var_agent.agent.prompts import SYSTEM_PROMPT, build_reasoning_prompt
from var_agent.agent.state import AgentState
from var_agent.critic.validator import format_feedback, validate_draft
from var_agent.domain.enums import DecisionOutcome, FactStatus
from var_agent.domain.models import AgentStep, Decision, DraftReasoning, FactBreakdown
from var_agent.llm.base import LLMProvider, generate_structured
from var_agent.retrieval.retriever import LawRetriever
from var_agent.rules.engine import run_deterministic_tools


def _step(state: AgentState, node: str, summary: str) -> AgentStep:
    return AgentStep(step=len(state.get("trace", [])) + 1, node=node, summary=summary)


class AgentRuntime:
    def __init__(self, retriever: LawRetriever, llm: LLMProvider, max_revisions: int = 2) -> None:
        self.retriever = retriever
        self.llm = llm
        self.max_revisions = max_revisions

    # -- nodes ------------------------------------------------------------

    def classify_incident(self, state: AgentState) -> dict:
        incident = state["incident"]
        summary = (
            f"category={incident.category.value} subtype={incident.subtype.value} "
            f"-> deterministic tools + law tag '{incident.subtype.value}' selected"
        )
        return {"trace": state["trace"] + [_step(state, "classify_incident", summary)]}

    def gather_evidence(self, state: AgentState) -> dict:
        bundle = run_deterministic_tools(state["incident"])
        counts = {
            status.value: len(bundle.by_status(status))
            for status in (FactStatus.OBSERVED, FactStatus.INFERRED, FactStatus.UNKNOWN)
        }
        summary = f"{len(bundle.items)} evidence item(s) gathered — {counts}"
        return {
            "evidence": bundle,
            "trace": state["trace"] + [_step(state, "gather_evidence", summary)],
        }

    def retrieve_laws(self, state: AgentState) -> dict:
        incident = state["incident"]
        query = f"{incident.subtype.value.replace('_', ' ')}: {incident.description}"
        laws = self.retriever.retrieve(query, top_k=4, tag_filter=incident.subtype.value)
        summary = f"retrieved {len(laws)} law reference(s): {[law.law_id for law in laws]}"
        return {"laws": laws, "trace": state["trace"] + [_step(state, "retrieve_laws", summary)]}

    def reason(self, state: AgentState) -> dict:
        prior_report = state.get("critic_report")
        revision_count = state.get("revision_count", 0)
        critic_feedback = None
        if prior_report is not None and not prior_report.passed:
            critic_feedback = format_feedback(prior_report)
            revision_count += 1

        prompt = build_reasoning_prompt(
            state["incident"], state["evidence"], state["laws"], critic_feedback
        )
        draft = generate_structured(self.llm, SYSTEM_PROMPT, prompt, DraftReasoning)
        summary = f"draft outcome={draft.outcome.value} confidence={draft.confidence:.2f}"
        if critic_feedback:
            summary = f"[revision {revision_count}] {summary}"
        return {
            "draft": draft,
            "revision_count": revision_count,
            "trace": state["trace"] + [_step(state, "reason", summary)],
        }

    def critic(self, state: AgentState) -> dict:
        report = validate_draft(state["draft"], state["evidence"], state["laws"])
        summary = (
            f"passed={report.passed} issues={len(report.issues)} "
            f"checked_claims={report.checked_claims} checked_laws={report.checked_law_citations}"
        )
        return {
            "critic_report": report,
            "trace": state["trace"] + [_step(state, "critic", summary)],
        }

    def finalize(self, state: AgentState) -> dict:
        draft = state["draft"]
        report = state["critic_report"]
        evidence = state["evidence"]
        laws = state["laws"]

        outcome = draft.outcome
        confidence = draft.confidence
        forced_inconclusive = not report.passed
        if forced_inconclusive:
            outcome = DecisionOutcome.INCONCLUSIVE
            confidence = min(confidence, 0.3)

        cited_evidence_ids = {f.evidence_id for f in draft.claimed_facts}
        evidence_used = [e for e in evidence.items if e.evidence_id in cited_evidence_ids]
        cited_law_ids = set(draft.law_ids_cited)
        law_references = [law for law in laws if law.law_id in cited_law_ids]

        fact_breakdown = FactBreakdown(
            observed=[e.summary for e in evidence.by_status(FactStatus.OBSERVED)],
            inferred=[e.summary for e in evidence.by_status(FactStatus.INFERRED)],
            unknown=[e.summary for e in evidence.by_status(FactStatus.UNKNOWN)],
        )

        summary = f"final outcome={outcome.value} confidence={confidence:.2f} forced_inconclusive={forced_inconclusive}"
        trace = state["trace"] + [_step(state, "finalize", summary)]

        decision = Decision(
            incident_id=state["incident"].incident_id,
            outcome=outcome,
            confidence=confidence,
            rationale=draft.rationale,
            evidence_used=evidence_used,
            law_references=law_references,
            fact_breakdown=fact_breakdown,
            critic_report=report,
            revisions=state.get("revision_count", 0),
            trace=trace,
        )
        return {"final_decision": decision, "trace": trace}

    # -- routing ------------------------------------------------------------

    def route_after_critic(self, state: AgentState) -> str:
        report = state["critic_report"]
        if report.passed:
            return "finalize"
        if state.get("revision_count", 0) >= self.max_revisions:
            return "finalize"
        return "reason"
