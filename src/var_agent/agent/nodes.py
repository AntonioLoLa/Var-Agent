"""LangGraph nodes.

Tools are picked deterministically from the incident subtype: small local models are
unreliable at multi-step tool calling.
"""

from __future__ import annotations

from typing import Any

from var_agent.agent.prompts import SYSTEM_PROMPT, build_reasoning_prompt, draft_json_schema
from var_agent.agent.state import AgentState
from var_agent.critic.validator import format_feedback, validate_draft
from var_agent.domain.enums import DecisionOutcome, FactStatus
from var_agent.domain.models import AgentStep, Decision, DraftReasoning, FactBreakdown
from var_agent.llm.base import LLMProvider, generate_structured
from var_agent.retrieval.retriever import LawRetriever
from var_agent.rules.engine import run_deterministic_tools


def _required[T](value: T | None, name: str) -> T:
    if value is None:
        raise RuntimeError(f"agent state is missing '{name}'")
    return value


def _step(state: AgentState, node: str, summary: str) -> AgentStep:
    return AgentStep(step=len(state.get("trace", [])) + 1, node=node, summary=summary)


class AgentRuntime:
    def __init__(
        self,
        retriever: LawRetriever,
        llm: LLMProvider,
        max_revisions: int = 2,
        retrieval_top_k: int = 4,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.max_revisions = max_revisions
        self.retrieval_top_k = retrieval_top_k

    def classify_incident(self, state: AgentState) -> dict[str, Any]:
        incident = state["incident"]
        summary = (
            f"category={incident.category.value} subtype={incident.subtype.value} "
            f"-> deterministic tools + law tag '{incident.subtype.value}' selected"
        )
        return {"trace": state["trace"] + [_step(state, "classify_incident", summary)]}

    def gather_evidence(self, state: AgentState) -> dict[str, Any]:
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

    def retrieve_laws(self, state: AgentState) -> dict[str, Any]:
        incident = state["incident"]
        laws = self.retriever.retrieve_for_incident(incident, top_k=self.retrieval_top_k)
        summary = f"retrieved {len(laws)} law reference(s): {[law.law_id for law in laws]}"
        return {"laws": laws, "trace": state["trace"] + [_step(state, "retrieve_laws", summary)]}

    def reason(self, state: AgentState) -> dict[str, Any]:
        prior_report = state.get("critic_report")
        revision_count = state.get("revision_count", 0)
        critic_feedback = None
        if prior_report is not None and not prior_report.passed:
            critic_feedback = format_feedback(prior_report)
            revision_count += 1

        prompt = build_reasoning_prompt(
            state["incident"], state["evidence"], state["laws"], critic_feedback
        )
        json_schema = draft_json_schema(
            state["incident"].category, state["evidence"], state["laws"]
        )
        draft = generate_structured(
            self.llm, SYSTEM_PROMPT, prompt, DraftReasoning, json_schema=json_schema
        )
        summary = f"draft outcome={draft.outcome.value} confidence={draft.confidence:.2f}"
        if critic_feedback:
            summary = f"[revision {revision_count}] {summary}"
        return {
            "draft": draft,
            "revision_count": revision_count,
            "trace": state["trace"] + [_step(state, "reason", summary)],
        }

    def critic(self, state: AgentState) -> dict[str, Any]:
        draft = _required(state.get("draft"), "draft")
        report = validate_draft(
            draft, state["evidence"], state["laws"], category=state["incident"].category
        )
        summary = (
            f"passed={report.passed} issues={len(report.issues)} "
            f"checked_claims={report.checked_claims} checked_laws={report.checked_law_citations}"
        )
        return {
            "critic_report": report,
            "trace": state["trace"] + [_step(state, "critic", summary)],
        }

    def finalize(self, state: AgentState) -> dict[str, Any]:
        draft = _required(state.get("draft"), "draft")
        report = _required(state.get("critic_report"), "critic_report")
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

    def route_after_critic(self, state: AgentState) -> str:
        report = _required(state.get("critic_report"), "critic_report")
        if report.passed:
            return "finalize"
        if state.get("revision_count", 0) >= self.max_revisions:
            return "finalize"
        return "reason"
