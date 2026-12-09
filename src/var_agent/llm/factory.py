"""Provider selection.

`VAR_AGENT_LLM_PROVIDER=ollama` (the default) tries to reach a local Ollama
server and uses it. If Ollama is not running — a very likely situation the
first time someone clones this repo — we degrade to `FakeProvider` rather
than hard-failing, so `make run` / the API / the eval harness all still work
out of the box. This is logged loudly so it is never mistaken for a real
model's output.
"""

from __future__ import annotations

import logging

from var_agent.config import Settings
from var_agent.llm.base import LLMProvider
from var_agent.llm.fake_provider import FakeProvider
from var_agent.llm.ollama_provider import OllamaProvider

logger = logging.getLogger(__name__)


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeProvider()

    if settings.llm_provider != "ollama":
        raise ValueError(f"Unknown VAR_AGENT_LLM_PROVIDER: {settings.llm_provider!r}")

    provider = OllamaProvider(host=settings.ollama_host, model=settings.ollama_model)
    status = provider.status()
    if not status.server_up:
        logger.warning(
            "Ollama is not reachable at %s — falling back to the deterministic FakeProvider. "
            "Install Ollama and make sure it's running for real LLM reasoning (see README).",
            settings.ollama_host,
        )
        return FakeProvider()
    if not status.model_available:
        logger.warning(
            "Ollama is running at %s but model %r is not pulled yet (available: %s) — "
            "falling back to the deterministic FakeProvider. Run `ollama pull %s` and restart.",
            settings.ollama_host,
            settings.ollama_model,
            status.available_models or "none",
            settings.ollama_model,
        )
        return FakeProvider()
    return provider
