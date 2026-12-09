"""Core Pydantic v2 domain models.

These models are the contract between every layer of the system: the API,
the deterministic rule engine, the retriever, the LangGraph agent, and the
critic all speak this vocabulary. Keeping it in one module (rather than
scattering ad-hoc dicts through the codebase) is what lets the critic verify
"every claim traces back to an evidence id" mechanically instead of by prompt
convention alone.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from var_agent.domain.enums import (
    DecisionOutcome,
    EvidenceSource,
    FactStatus,
    IncidentCategory,
    IncidentSubtype,
    PlayerRole,
)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------
# Incident input
# --------------------------------------------------------------------------


class PitchLocation(BaseModel):
    """Pitch coordinates in a normalized 0-100 x 0-100 grid (own goal line to
    opponent goal line), matching common tracking-data conventions."""

    x: float = Field(ge=0, le=100, description="0 = own goal line, 100 = opponent goal line")
    y: float = Field(ge=0, le=100, description="0 = left touchline, 100 = right touchline")
    zone: str | None = Field(default=None, description="Human-readable zone, e.g. 'penalty area'")


class PlayerInvolvement(BaseModel):
    player_id: str
    name: str
    team: str
    role: PlayerRole
    location: PitchLocation | None = None


class ObservedFact(BaseModel):
    """A single fact taken as ground truth from the incident input.

    This is the only place where "facts" enter the system from outside the
    deterministic tools — the LLM never adds to this list, it only reads it.
    """

    key: str = Field(description="Short machine-friendly identifier, e.g. 'contact_point'")
    value: str
    status: FactStatus = FactStatus.OBSERVED


class Incident(BaseModel):
    """The structured input handed to the agent — the equivalent of the
    referee's on-field account plus available tracking/camera data."""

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


# --------------------------------------------------------------------------
# Evidence & law grounding
# --------------------------------------------------------------------------


class LawReference(BaseModel):
    """A citation into the IFAB Laws of the Game knowledge base."""

    law_id: str = Field(description="Stable id, e.g. 'law11_offside_definition'")
    law_number: str = Field(description="e.g. 'Law 11'")
    title: str
    snippet: str = Field(description="The retrieved excerpt actually shown to the LLM")
    score: float = Field(default=0.0, description="Retriever similarity score")


class EvidenceItem(BaseModel):
    """One atomic piece of evidence, always traceable to a source and tagged
    with its epistemic status. The final decision's `evidence_used` list is
    built exclusively from these — never from free text the LLM invents."""

    evidence_id: str = Field(default_factory=lambda: _new_id("ev"))
    source: EvidenceSource
    status: FactStatus
    summary: str = Field(description="Short human-readable statement of the evidence")
    detail: str | None = Field(default=None, description="Optional longer explanation")
    law_reference: LawReference | None = None


class EvidenceBundle(BaseModel):
    """Everything gathered for one incident before reasoning starts."""

    items: list[EvidenceItem] = Field(default_factory=list)

    def by_status(self, status: FactStatus) -> list[EvidenceItem]:
        return [e for e in self.items if e.status == status]

    def ids(self) -> set[str]:
        return {e.evidence_id for e in self.items}


# --------------------------------------------------------------------------
# Reasoning trace (agent observability)
# --------------------------------------------------------------------------


class AgentStep(BaseModel):
    """One node execution in the LangGraph run — the visible agent trace."""

    step: int
    node: str
    summary: str
    timestamp: datetime = Field(default_factory=_utcnow)


# --------------------------------------------------------------------------
# Draft reasoning produced by the LLM (structured output, pre-critic)
# --------------------------------------------------------------------------


class ClaimedFact(BaseModel):
    """A single factual claim the LLM makes in its reasoning, along with the
    evidence id it says supports it. The critic checks this id actually
    exists and actually supports the status claimed."""

    statement: str
    evidence_id: str
    status: FactStatus


class DraftReasoning(BaseModel):
    """Structured output requested from the LLM at the `reason` node.

    Constrained on purpose: the LLM cannot free-associate, it must fill in
    this schema, citing evidence ids and law ids it was given.
    """

    outcome: DecisionOutcome
    confidence: float = Field(ge=0.0, le=1.0)
    claimed_facts: list[ClaimedFact] = Field(default_factory=list)
    law_ids_cited: list[str] = Field(default_factory=list)
    rationale: str = Field(description="Free-text explanation, must only reference cited facts/laws")


# --------------------------------------------------------------------------
# Critic
# --------------------------------------------------------------------------


class CriticIssue(BaseModel):
    code: str = Field(description="Machine-readable issue code, e.g. 'unsupported_claim'")
    message: str
    severity: str = Field(default="error", description="'error' blocks finalization, 'warning' does not")


class CriticReport(BaseModel):
    passed: bool
    issues: list[CriticIssue] = Field(default_factory=list)
    checked_claims: int = 0
    checked_law_citations: int = 0

    @property
    def has_blocking_issues(self) -> bool:
        return any(i.severity == "error" for i in self.issues)


# --------------------------------------------------------------------------
# Final decision (API output)
# --------------------------------------------------------------------------


class FactBreakdown(BaseModel):
    observed: list[str] = Field(default_factory=list)
    inferred: list[str] = Field(default_factory=list)
    unknown: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """The final, verified VAR recommendation returned to the caller."""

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
