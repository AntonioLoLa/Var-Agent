"""LLM provider protocol and schema-validated generation with a corrective retry."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

JsonSchema = dict[str, Any]


class LLMProvider(Protocol):
    def complete_json(
        self, system_prompt: str, user_prompt: str, json_schema: JsonSchema | None = None
    ) -> str: ...


class StructuredGenerationError(RuntimeError):
    """No schema-valid output after all retries."""


def generate_structured[T: BaseModel](
    provider: LLMProvider,
    system_prompt: str,
    user_prompt: str,
    schema: type[T],
    max_retries: int = 1,
    json_schema: JsonSchema | None = None,
) -> T:
    """`json_schema` may narrow `schema` (e.g. enums); providers that support it decode with it."""
    json_schema = json_schema or schema.model_json_schema()
    last_error: Exception | None = None
    prompt = user_prompt
    for _ in range(max_retries + 1):
        raw = provider.complete_json(system_prompt, prompt, json_schema)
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
