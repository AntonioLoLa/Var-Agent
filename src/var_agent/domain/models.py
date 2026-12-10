"""Pydantic models shared by every layer."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from var_agent.domain.enums import (
    DecisionOutcome,
    EvidenceSource,
    FactStatus,
    IncidentCategory,
    IncidentSubtype,
    PlayerRole,
)


class ApiModel(BaseModel):
    # A field with a default is always present in responses: mark it required there, so
    # generated clients don't see every list as optional.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class PitchLocation(ApiModel):
    """Normalised 0-100 pitch grid."""

    x: float = Field(ge=0, le=100, description="0 = own goal line, 100 = opponent goal line")
    y: float = Field(ge=0, le=100, description="0 = left touchline, 100 = right touchline")
    zone: str | None = Field(default=None, description="Human-readable zone, e.g. 'penalty area'")


class PlayerInvolvement(ApiModel):
    player_id: str
    name: str
    team: str
    role: PlayerRole
    location: PitchLocation | None = None


class ObservedFact(ApiModel):
    """Ground-truth fact from the incident input. The LLM only reads these."""

    key: str = Field(description="Short machine-friendly identifier, e.g. 'contact_point'")
    value: str
    status: FactStatus = FactStatus.OBSERVED


class Incident(ApiModel):

    incident_id: str = Field(default_factory=lambda: _new_id("incident"))
    match_minute: int = Field(ge=0, le=130)
    category: IncidentCategory
    subtype: IncidentSubtype = IncidentSubtype.OTHER
    description: str = Field(description="Referee-visible textual account of what happened")
    on_field_decision: str = Field(description="What the referee originally decided/awarded")
    location: PitchLocation | None = None
    players: list[PlayerInvolvement] = Field(default_factory=list)
    observed_facts: list[ObservedFact] = Field(default_factory=list)
    signals: dict[str, float | int | str | bool] = Field(
        default_factory=dict,
        description=(
            "Raw structured signals available to deterministic tools, e.g. "
            "{'attacker_x': 87.5, 'last_defender_x': 85.0} for an offside check."
        ),
    )

    @field_validator("description", "on_field_decision")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be blank")
        return v


class LawReference(ApiModel):

    law_id: str = Field(description="Stable id, e.g. 'law11_offside_definition'")
    law_number: str = Field(description="e.g. 'Law 11'")
    title: str
    snippet: str = Field(description="The retrieved excerpt actually shown to the LLM")
    page: int | None = Field(default=None, description="Page in the IFAB booklet, if official")
    score: float = Field(default=0.0, description="Retriever similarity score")


class EvidenceItem(ApiModel):

    evidence_id: str = Field(default_factory=lambda: _new_id("ev"))
    source: EvidenceSource
    status: FactStatus
    summary: str = Field(description="Short human-readable statement of the evidence")
    detail: str | None = Field(default=None, description="Optional longer explanation")
    law_reference: LawReference | None = None


class EvidenceBundle(ApiModel):

    items: list[EvidenceItem] = Field(default_factory=list)

    def by_status(self, status: FactStatus) -> list[EvidenceItem]:
        return [e for e in self.items if e.status == status]

    def ids(self) -> set[str]:
        return {e.evidence_id for e in self.items}


class AgentStep(ApiModel):

    step: int
    node: str
    summary: str
    timestamp: datetime = Field(default_factory=_utcnow)


class ClaimedFact(ApiModel):
    """A claim made by the LLM, tied to the evidence id that supports it."""

    statement: str
    evidence_id: str
    status: FactStatus


class DraftReasoning(ApiModel):
    """Structured output of the `reason` node."""

    outcome: DecisionOutcome
    confidence: float = Field(ge=0.0, le=1.0)
    claimed_facts: list[ClaimedFact] = Field(default_factory=list)
    law_ids_cited: list[str] = Field(default_factory=list)
    rationale: str = Field(
        description="Free-text explanation, must only reference cited facts/laws"
    )
    correct_decision: str = Field(
        default="", description="What the decision should be, e.g. 'goal stands'"
    )
    on_field_correct: bool | None = Field(
        default=None, description="Whether the on-field decision matches the correct decision"
    )


class CriticIssue(ApiModel):
    code: str = Field(description="Machine-readable issue code, e.g. 'unsupported_claim'")
    message: str
    severity: str = Field(
        default="error", description="'error' blocks finalization, 'warning' does not"
    )


class CriticReport(ApiModel):
    passed: bool
    issues: list[CriticIssue] = Field(default_factory=list)
    checked_claims: int = 0
    checked_law_citations: int = 0

    @property
    def has_blocking_issues(self) -> bool:
        return any(i.severity == "error" for i in self.issues)


class FactBreakdown(ApiModel):
    observed: list[str] = Field(default_factory=list)
    inferred: list[str] = Field(default_factory=list)
    unknown: list[str] = Field(default_factory=list)


class Decision(ApiModel):

    decision_id: str = Field(default_factory=lambda: _new_id("decision"))
    incident_id: str
    outcome: DecisionOutcome
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    evidence_used: list[EvidenceItem] = Field(default_factory=list)
    law_references: list[LawReference] = Field(default_factory=list)
    fact_breakdown: FactBreakdown = Field(default_factory=FactBreakdown)
    critic_report: CriticReport
    revisions: int = 0
    trace: list[AgentStep] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utcnow)
