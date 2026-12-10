"""Ollama provider in JSON mode, which small local models handle better than tool calling."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree
from opentelemetry.trace import SpanKind

from var_agent.llm.base import JsonSchema
from var_agent.observability import llm_duration, token_usage, tracer

logger = logging.getLogger(__name__)


@dataclass
class OllamaStatus:
    server_up: bool
    model_available: bool
    available_models: list[str] = field(default_factory=list)


class OllamaProvider:
    def __init__(
        self,
        host: str,
        model: str,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
        num_ctx: int = 8192,
    ) -> None:
        self._host = host.rstrip("/")
        self._model = model
        self._num_ctx = num_ctx
        self._client = client or httpx.Client(timeout=timeout)

    # No-op unless LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set.
    @traceable(run_type="llm", name="ollama.chat")
    def complete_json(
        self, system_prompt: str, user_prompt: str, json_schema: JsonSchema | None = None
    ) -> str:
        attributes = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": "ollama",
            "gen_ai.request.model": self._model,
        }
        with tracer.start_as_current_span(
            f"chat {self._model}", kind=SpanKind.CLIENT, attributes=attributes
        ) as span:
            start = time.perf_counter()
            body = self._chat(system_prompt, user_prompt, json_schema)
            llm_duration.record(time.perf_counter() - start, attributes)

            input_tokens = int(body.get("prompt_eval_count", 0))
            output_tokens = int(body.get("eval_count", 0))
            span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
            if input_tokens >= self._num_ctx:
                logger.warning(
                    "Prompt filled the %d-token context: Ollama truncated it.", self._num_ctx
                )
            token_usage.record(input_tokens, {**attributes, "gen_ai.token.type": "input"})
            token_usage.record(output_tokens, {**attributes, "gen_ai.token.type": "output"})
            if (run := get_current_run_tree()) is not None:
                run.metadata.update({"ls_provider": "ollama", "ls_model_name": self._model})
            content: str = body["message"]["content"]
            return content

    def _chat(
        self, system_prompt: str, user_prompt: str, json_schema: JsonSchema | None
    ) -> dict[str, Any]:
        response = self._client.post(
            f"{self._host}/api/chat",
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                # A JSON Schema here turns into a decoding grammar: the model cannot leave it.
                "format": json_schema or "json",
                "stream": False,
                # A decision is a few hundred tokens; the cap stops a model stuck in a loop.
                "options": {"temperature": 0, "num_ctx": self._num_ctx, "num_predict": 1024},
            },
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    def status(self) -> OllamaStatus:
        """Tell "server down" apart from "server up but model not pulled"."""
        try:
            response = self._client.get(f"{self._host}/api/tags", timeout=3.0)
        except httpx.HTTPError:
            return OllamaStatus(server_up=False, model_available=False)
        if response.status_code != 200:
            return OllamaStatus(server_up=False, model_available=False)

        available = [m.get("name", "") for m in response.json().get("models", [])]
        return OllamaStatus(
            server_up=True, model_available=self._model in available, available_models=available
        )

    def is_reachable(self) -> bool:
        status = self.status()
        return status.server_up and status.model_available
