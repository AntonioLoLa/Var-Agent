"""Settings from `VAR_AGENT_*` environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
LAWS_DIR = DATA_DIR / "laws"
EVAL_DIR = DATA_DIR / "eval"
INDEX_DIR = DATA_DIR / "faiss_index"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VAR_AGENT_", env_file=".env", extra="ignore")

    llm_provider: str = "ollama"  # "ollama" | "fake"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    # Ollama's default context is small enough to truncate a prompt with official law text.
    ollama_num_ctx: int = 8192

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    # "official" (built by `var-agent laws`), "curated" (the paraphrased fallback) or "auto".
    law_corpus: str = "auto"

    database_url: str = f"sqlite:///{DATA_DIR / 'var_agent.db'}"

    max_revisions: int = 2
    retrieval_top_k: int = 6

    log_level: str = "INFO"
    # Standard OpenTelemetry variable names, without the VAR_AGENT_ prefix.
    otel_exporter_otlp_endpoint: str = Field(
        default="", validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )
    otel_service_name: str = Field(default="var-agent", validation_alias="OTEL_SERVICE_NAME")


@lru_cache
def get_settings() -> Settings:
    return Settings()
