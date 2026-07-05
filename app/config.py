"""Zentrale Konfiguration per pydantic-settings aus .env / Umgebungsvariablen."""

from __future__ import annotations

from typing import Any, Final

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: Unsicherer Entwicklungs-Default. In Produktion wird ein Start damit verweigert.
DEFAULT_API_KEY: Final[str] = "zk-dev-key-12345"


class Settings(BaseSettings):
    """Anwendungskonfiguration – lädt aus .env und Umgebungsvariablen."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ──────────────────────────────────────────────
    #  Umgebung
    # ──────────────────────────────────────────────
    # development | staging | production. In "production" erzwingt ein
    # Sicherheitscheck starke Keys und eine CORS-Allowlist (Fail-fast beim Start).
    environment: str = "development"

    # ──────────────────────────────────────────────
    #  API Security
    # ──────────────────────────────────────────────
    api_key: str = DEFAULT_API_KEY
    # Separater Key für /admin/* (Reset, Not-Stop, Config). Leer -> fällt in
    # Nicht-Produktion auf api_key zurück; in Produktion Pflicht und != api_key.
    admin_api_key: str = ""
    api_key_header: str = "X-API-Key"

    # Kommaseparierte CORS-Allowlist. "*" ist nur außerhalb von Produktion erlaubt.
    cors_origins: str = "*"

    # ──────────────────────────────────────────────
    #  Rate-Limiting (in-process, pro Client-Key/IP)
    # ──────────────────────────────────────────────
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60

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

    # Verzeichnis, in das die Agenten erzeugten Code schreiben
    # (je Workflow ein Unterordner mit der workflow_id).
    generated_code_dir: str = "generated"

    # ──────────────────────────────────────────────
    #  Kosten / Budget
    # ──────────────────────────────────────────────
    # Hartes Token-Budget je Workflow (0 = unbegrenzt). Wird das Budget
    # überschritten, brechen weitere LLM-Aufrufe des Workflows ab.
    token_budget_per_workflow: int = 0
    # Preis-Overrides je Modell als JSON: {"modell": [input_pro_1M, output_pro_1M]}
    model_prices: dict[str, Any] = {}

    # ──────────────────────────────────────────────
    #  Workflow-Ausführung / Skalierung
    # ──────────────────────────────────────────────
    # inprocess = Hintergrund-Task im Web-Prozess (1 Worker; Default, kein Redis).
    # queue     = Ausführung an einen separaten Arq/Redis-Worker delegieren
    #             (horizontal skalierbar; benötigt REDIS_URL + laufenden Worker).
    workflow_backend: str = "inprocess"
    redis_url: str = "redis://localhost:6379/0"

    # ──────────────────────────────────────────────
    #  Phase 2: Tool-Ausführung / Sandbox
    # ──────────────────────────────────────────────
    # Erzeugte Dateien: harte Limits gegen Disk-Fill / Missbrauch.
    max_generated_file_bytes: int = 1_000_000  # 1 MB je Datei
    max_generated_files: int = 500  # je Workflow
    # Klar binäre/ausführbare Endungen werden nie geschrieben (Defense-in-Depth;
    # das Verzeichnis wird ohnehin nie automatisch ausgeführt).
    blocked_file_extensions: list[str] = [
        ".exe", ".dll", ".so", ".dylib", ".bin", ".msi", ".scr", ".com", ".o", ".a",
    ]
    # Command-Execution (git/gh/pytest ...): NUR Kommandos auf der Allowlist,
    # im Sandbox-Verzeichnis, mit Timeout. Standard AUS (Phase-1-sicher).
    enable_command_execution: bool = False
    command_allowlist: list[str] = ["git", "gh", "python", "pytest", "npm", "node"]
    command_timeout_seconds: int = 120
    # Human-in-the-Loop: privilegierte Aktionen müssen vor Ausführung per
    # Admin-Endpoint freigegeben werden.
    require_action_approval: bool = True

    # ──────────────────────────────────────────────
    #  Abgeleitete Helfer / Produktions-Sicherheitscheck
    # ──────────────────────────────────────────────
    @property
    def is_production(self) -> bool:
        return (self.environment or "").strip().lower() in ("production", "prod")

    @property
    def effective_admin_api_key(self) -> str:
        """Admin-Key; fällt außerhalb der Produktion auf den API-Key zurück."""
        return self.admin_api_key or self.api_key

    @property
    def cors_origins_list(self) -> list[str]:
        raw = (self.cors_origins or "").strip()
        if raw in ("", "*"):
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        """Verweigert in Produktion unsichere Defaults (Fail-fast beim Import)."""
        if not self.is_production:
            return self
        problems: list[str] = []
        if not self.api_key or self.api_key == DEFAULT_API_KEY:
            problems.append(
                "API_KEY ist leer oder der unsichere Default – setze einen starken, geheimen Key."
            )
        if "*" in self.cors_origins_list:
            problems.append(
                "CORS_ORIGINS darf in Produktion nicht '*' sein – setze eine explizite Allowlist."
            )
        if not self.admin_api_key:
            problems.append("ADMIN_API_KEY muss in Produktion gesetzt sein (getrennt von API_KEY).")
        elif self.admin_api_key == self.api_key:
            problems.append("ADMIN_API_KEY muss sich von API_KEY unterscheiden.")
        if problems:
            raise ValueError(
                "Produktions-Sicherheitscheck fehlgeschlagen (ENVIRONMENT=production):\n  - "
                + "\n  - ".join(problems)
            )
        return self


settings = Settings()

# Konstanten
VECTOR_DIMENSION: Final[int] = settings.vector_dimension
CHUNK_SIZE: Final[int] = settings.chunk_size
CHUNK_OVERLAP: Final[int] = settings.chunk_overlap
TOP_K: Final[int] = settings.top_k_results