"""LLM provider abstraction.

The rest of the codebase never imports Ollama (or any provider) directly —
it depends only on this `LLMProvider` protocol and the `generate_structured`
helper. This is what principle #9 ("keep the LLM provider abstract") means
concretely: swapping Ollama for, say, a local llama.cpp server or a different
model is a one-file change (`llm/ollama_provider.py` or a new sibling), never
a change to the agent graph.

Structured output is enforced at this layer, not trusted from the model:
`generate_structured` validates the raw JSON text against a Pydantic schema
and retries once with the validation error fed back to the model before
giving up. This is a second, independent line of defense against
hallucinated/malformed output, on top of prompt instructions.
"""

from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    """Minimal interface every LLM backend must implement."""

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        """Return raw text expected to be a single JSON object."""
        ...


class StructuredGenerationError(RuntimeError):
    """Raised when the provider could not produce schema-valid output
    even after a retry — surfaced to the caller instead of silently
    fabricating a decision."""


def generate_structured(
    provider: LLMProvider,
    system_prompt: str,
    user_prompt: str,
    schema: type[T],
    max_retries: int = 1,
) -> T:
    last_error: Exception | None = None
    prompt = user_prompt
    for attempt in range(max_retries + 1):
        raw = provider.complete_json(system_prompt, prompt)
        try:
            return schema.model_validate_json(raw)
        except (ValidationError, ValueError) as exc:
            last_error = exc
            prompt = (
                f"{user_prompt}\n\n"
                f"Your previous response was invalid JSON for the required schema.\n"
                f"Previous response:\n{raw}\n\n"
                f"Validation error:\n{exc}\n\n"
                f"Return ONLY a corrected JSON object, no other text."
            )
    raise StructuredGenerationError(
        f"Provider failed to produce schema-valid {schema.__name__} after "
        f"{max_retries + 1} attempt(s): {last_error}"
    )
