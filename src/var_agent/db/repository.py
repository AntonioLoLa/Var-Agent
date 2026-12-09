from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from var_agent.db.models import DecisionRecord
from var_agent.domain.models import Decision, Incident


def save_decision(session: Session, incident: Incident, decision: Decision) -> DecisionRecord:
    record = DecisionRecord(
        decision_id=decision.decision_id,
        incident_id=incident.incident_id,
        outcome=decision.outcome.value,
        confidence=decision.confidence,
        passed_critic=decision.critic_report.passed,
        incident_json=incident.model_dump(mode="json"),
        decision_json=decision.model_dump(mode="json"),
    )
    session.add(record)
    session.flush()
    return record


def get_decision(session: Session, decision_id: str) -> DecisionRecord | None:
    return session.get(DecisionRecord, decision_id)


def list_decisions(session: Session, limit: int = 50) -> list[DecisionRecord]:
    stmt = select(DecisionRecord).order_by(DecisionRecord.created_at.desc()).limit(limit)
    return list(session.execute(stmt).scalars())
