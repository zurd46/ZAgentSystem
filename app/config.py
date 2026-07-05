"""Zentrale Konfiguration per pydantic-settings aus .env / Umgebungsvariablen."""

from __future__ import annotations

from typing import Final

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Anwendungskonfiguration – lädt aus .env und Umgebungsvariablen."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ──────────────────────────────────────────────
    #  API Security
    # ──────────────────────────────────────────────
    api_key: str = "zk-dev-key-12345"
    api_key_header: str = "X-API-Key"

    # ──────────────────────────────────────────────
    #  OpenAI / LLM
    # ──────────────────────────────────────────────
    openai_api_key: str = ""
    openai_model: str = "gpt-4-turbo"
    openai_embedding_model: str = "text-embedding-3-small"

    # ──────────────────────────────────────────────
    #  Datenbank
    # ──────────────────────────────────────────────
    database_url: str = "postgresql+psycopg2://zagent:zagent@localhost:5432/zagentsystem"

    # ──────────────────────────────────────────────
    #  RAG
    # ──────────────────────────────────────────────
    vector_dimension: int = 1536
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k_results: int = 5

    # ──────────────────────────────────────────────
    #  Orchestrierung
    # ──────────────────────────────────────────────
    max_workflow_steps: int = 50
    default_timeout_seconds: int = 300
    max_agent_retries: int = 3

    # ──────────────────────────────────────────────
    #  Logging
    # ──────────────────────────────────────────────
    log_level: str = "INFO"
    log_format: str = "json"

    # ──────────────────────────────────────────────
    #  Agenten
    # ──────────────────────────────────────────────
    agent_temperature: float = 0.2
    agent_max_tokens: int = 4096


settings = Settings()

# Konstanten
VECTOR_DIMENSION: Final[int] = settings.vector_dimension
CHUNK_SIZE: Final[int] = settings.chunk_size
CHUNK_OVERLAP: Final[int] = settings.chunk_overlap
TOP_K: Final[int] = settings.top_k_results