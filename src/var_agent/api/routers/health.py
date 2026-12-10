from __future__ import annotations

from fastapi import APIRouter

from var_agent.api.deps import LLMProviderDep, RetrieverDep, SettingsDep
from var_agent.api.schemas import HealthStatus
from var_agent.llm.ollama_provider import OllamaProvider

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
def health(settings: SettingsDep, llm: LLMProviderDep, retriever: RetrieverDep) -> HealthStatus:
    """`llm_provider` is fixed at startup; `ollama_*` is a live probe, null with the fake provider."""
    health = HealthStatus(
        status="ok",
        llm_provider=type(llm).__name__,
        laws_indexed=len(retriever.corpus.entries),
        law_corpus=retriever.corpus.source,
    )
    # Probing an absent Ollama host can take longer than the container healthcheck allows.
    if settings.llm_provider == "fake":
        return health
    status = OllamaProvider(
        host=settings.ollama_host, model=settings.ollama_model, num_ctx=settings.ollama_num_ctx
    ).status()
    health.ollama_server_up = status.server_up
    health.ollama_model_available = status.model_available
    health.ollama_available_models = status.available_models
    return health
