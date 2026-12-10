from __future__ import annotations

from datetime import datetime

from var_agent.domain.models import ApiModel


class DecisionSummary(ApiModel):
    decision_id: str
    incident_id: str
    outcome: str
    confidence: float
    passed_critic: bool
    created_at: datetime


class HealthStatus(ApiModel):
    status: str
    llm_provider: str
    ollama_server_up: bool | None = None
    ollama_model_available: bool | None = None
    ollama_available_models: list[str] | None = None
    laws_indexed: int
    law_corpus: str
