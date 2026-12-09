"""Ollama-backed LLM provider — local inference, no API key, no cloud.

Uses Ollama's `/api/chat` endpoint with `format: "json"` (JSON mode), which
is supported by essentially every model Ollama serves, rather than relying
on native tool-calling support (which only a subset of local models
implement reliably). This keeps the provider swap-in compatible with small
quantized models like `llama3.2:3b` or `qwen2.5:7b`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx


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

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client.post(
            f"{self._host}/api/chat",
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.1},
            },
        )
        response.raise_for_status()
        return response.json()["message"]["content"]

    def status(self) -> OllamaStatus:
        """Distinguishes "server unreachable" from "server up but the
        configured model was never pulled" — a server that's up but missing
        the model would pass a naive reachability check and then 404 on the
        first real `/api/chat` call, which is exactly what happened when a
        `ollama pull` was interrupted by a network error."""

        try:
            response = self._client.get(f"{self._host}/api/tags", timeout=3.0)
        except httpx.HTTPError:
            return OllamaStatus(server_up=False, model_available=False)
        if response.status_code != 200:
            return OllamaStatus(server_up=False, model_available=False)

        available = [m.get("name", "") for m in response.json().get("models", [])]
        return OllamaStatus(server_up=True, model_available=self._model in available, available_models=available)

    def is_reachable(self) -> bool:
        """True only if the server is up AND the configured model is pulled —
        i.e. `complete_json` is actually expected to work."""

        status = self.status()
        return status.server_up and status.model_available
