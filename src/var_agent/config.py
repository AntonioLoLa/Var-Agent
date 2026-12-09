"""Application settings, loaded from environment / .env — no secrets required."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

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
    ollama_model: str = "llama3.2:3b"

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    database_url: str = f"sqlite:///{DATA_DIR / 'var_agent.db'}"

    max_revisions: int = 2
    retrieval_top_k: int = 4


@lru_cache
def get_settings() -> Settings:
    return Settings()
