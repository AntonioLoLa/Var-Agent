from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DecisionSummary(BaseModel):
    decision_id: str
    incident_id: str
    outcome: str
    confidence: float
    passed_critic: bool
    created_at: datetime


class HealthStatus(BaseModel):
    status: str
    llm_provider: str
    ollama_server_up: bool | None = None
    ollama_model_available: bool | None = None
    ollama_available_models: list[str] | None = None
    laws_indexed: int
