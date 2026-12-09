from __future__ import annotations

from fastapi import APIRouter, HTTPException

from var_agent.agent.graph import run_agent
from var_agent.api.deps import LLMProviderDep, RetrieverDep, SessionFactoryDep, SettingsDep
from var_agent.api.schemas import DecisionSummary
from var_agent.db.repository import get_decision, list_decisions, save_decision
from var_agent.db.session import session_scope
from var_agent.domain.models import Decision, Incident

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("/analyze", response_model=Decision)
def analyze_incident(
    incident: Incident,
    settings: SettingsDep,
    retriever: RetrieverDep,
    llm: LLMProviderDep,
    session_factory: SessionFactoryDep,
) -> Decision:
    decision = run_agent(incident, retriever, llm, max_revisions=settings.max_revisions)
    with session_scope(session_factory) as session:
        save_decision(session, incident, decision)
    return decision


@router.get("", response_model=list[DecisionSummary])
def list_recent_decisions(
    session_factory: SessionFactoryDep, limit: int = 50
) -> list[DecisionSummary]:
    with session_scope(session_factory) as session:
        records = list_decisions(session, limit=limit)
        return [
            DecisionSummary(
                decision_id=r.decision_id,
                incident_id=r.incident_id,
                outcome=r.outcome,
                confidence=r.confidence,
                passed_critic=r.passed_critic,
                created_at=r.created_at,
            )
            for r in records
        ]


@router.get("/{decision_id}", response_model=Decision)
def get_decision_by_id(decision_id: str, session_factory: SessionFactoryDep) -> Decision:
    with session_scope(session_factory) as session:
        record = get_decision(session, decision_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Decision '{decision_id}' not found")
        return Decision.model_validate(record.decision_json)
