"""Ollama provider in JSON mode, which small local models handle better than tool calling."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from var_agent.llm.base import JsonSchema


@dataclass
class OllamaStatus:
    server_up: bool
    model_available: bool
    available_models: list[str] = field(default_factory=list)


class OllamaProvider:
    def __init__(self, host: str, model: str, timeout: float = 120.0) -> None:
        self._host = host.rstrip("/")
        self._model = model
        self._client = httpx.Client(timeout=timeout)

    def complete_json(
        self, system_prompt: str, user_prompt: str, json_schema: JsonSchema | None = None
    ) -> str:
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
                "options": {"temperature": 0},
            },
        )
        response.raise_for_status()
        content: str = response.json()["message"]["content"]
        return content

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
