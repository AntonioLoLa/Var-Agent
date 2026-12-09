from __future__ import annotations

from fastapi import APIRouter

from var_agent.api.deps import LLMProviderDep, RetrieverDep, SettingsDep
from var_agent.api.schemas import HealthStatus
from var_agent.llm.ollama_provider import OllamaProvider

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
def health(settings: SettingsDep, llm: LLMProviderDep, retriever: RetrieverDep) -> HealthStatus:
    """`llm_provider` is fixed at startup; the `ollama_*` fields are a live probe."""

    probe = OllamaProvider(host=settings.ollama_host, model=settings.ollama_model)
    status = probe.status()

    return HealthStatus(
        status="ok",
        llm_provider=type(llm).__name__,
        ollama_server_up=status.server_up,
        ollama_model_available=status.model_available,
        ollama_available_models=status.available_models,
        laws_indexed=len(retriever._laws),
    )
