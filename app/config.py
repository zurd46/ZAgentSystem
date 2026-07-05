"""Zentrale Konfiguration per pydantic-settings aus .env / Umgebungsvariablen."""

from __future__ import annotations

from typing import Any, Final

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
    #  LLM Provider-Auswahl
    # ──────────────────────────────────────────────
    # Unterstützt: openai | openrouter | together | lmstudio | ollama
    # Alle Provider sprechen die OpenAI-kompatible Chat-Completions-API.
    llm_provider: str = "openrouter"

    # Generische Overrides (leer lassen -> Provider-Defaults werden genutzt).
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""

    # ──────────────────────────────────────────────
    #  OpenAI
    # ──────────────────────────────────────────────
    openai_api_key: str = ""
    openai_model: str = "gpt-4-turbo"
    openai_embedding_model: str = "text-embedding-3-small"

    # ──────────────────────────────────────────────
    #  OpenRouter (https://openrouter.ai)
    # ──────────────────────────────────────────────
    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4o-mini"

    # ──────────────────────────────────────────────
    #  Together AI (https://together.ai)
    # ──────────────────────────────────────────────
    together_api_key: str = ""
    together_model: str = "meta-llama/Llama-3.3-70B-Instruct-Turbo"
    together_embedding_model: str = "togethercomputer/m2-bert-80M-8k-retrieval"

    # ──────────────────────────────────────────────
    #  LM Studio (lokal, OpenAI-kompatibler Server)
    # ──────────────────────────────────────────────
    lmstudio_base_url: str = "http://localhost:1234/v1"
    lmstudio_api_key: str = "lm-studio"
    lmstudio_model: str = "local-model"
    lmstudio_embedding_model: str = "text-embedding-nomic-embed-text-v1.5"

    # ──────────────────────────────────────────────
    #  Ollama (lokal, OpenAI-kompatibler Endpunkt unter /v1)
    # ──────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_api_key: str = "ollama"
    ollama_model: str = "llama3.1"
    ollama_embedding_model: str = "nomic-embed-text"

    # ──────────────────────────────────────────────
    #  Embeddings
    # ──────────────────────────────────────────────
    # Provider für Embeddings (leer -> nutzt llm_provider).
    # HINWEIS: OpenRouter bietet KEINEN Embeddings-Endpunkt ->
    # Standard = lmstudio (lokal, OpenAI-frei). Alternativen: together/ollama.
    embedding_provider: str = "lmstudio"
    embedding_model: str = ""

    # ──────────────────────────────────────────────
    #  Datenbank
    # ──────────────────────────────────────────────
    database_url: str = "postgresql+psycopg2://zagent:zagent@localhost:5432/zagentsystem"

    # ──────────────────────────────────────────────
    #  RAG
    # ──────────────────────────────────────────────
    vector_dimension: int = 768  # nomic-embed-text (LM Studio-Standard); OpenAI = 1536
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

    # Max. gleichzeitige LLM-Aufrufe. Lokale Backends (LM Studio/Ollama) bedienen
    # nur EIN Modell -> 1 serialisiert und verhindert „Model unloaded"-Churn.
    llm_max_concurrency: int = 1
    # Retries bei transienten LLM-Fehlern (z. B. „Model unloaded" während JIT-Reload).
    llm_retries: int = 4

    # Per-Agent-Overrides: Rolle -> {provider?, model?, temperature?, max_tokens?}
    # Als JSON in der Umgebungsvariable AGENT_OVERRIDES setzen, z. B.:
    #   AGENT_OVERRIDES={"architect":{"provider":"openrouter","model":"anthropic/claude-3.5-sonnet"},
    #                    "backend":{"provider":"ollama","model":"qwen2.5-coder"}}
    # Leere/fehlende Felder fallen auf die globalen Defaults zurück.
    agent_overrides: dict[str, dict[str, Any]] = {}


settings = Settings()

# Konstanten
VECTOR_DIMENSION: Final[int] = settings.vector_dimension
CHUNK_SIZE: Final[int] = settings.chunk_size
CHUNK_OVERLAP: Final[int] = settings.chunk_overlap
TOP_K: Final[int] = settings.top_k_results