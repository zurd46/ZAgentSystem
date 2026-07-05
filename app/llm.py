"""LLM-Provider-Factory – unterstützt OpenAI, OpenRouter, Together AI, LM Studio, Ollama.

Alle Provider nutzen die OpenAI-kompatible Chat-Completions-API,
sodass ``langchain-openai`` als einzige Abhängigkeit ausreicht.
"""

from __future__ import annotations

from typing import Any

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from loguru import logger

from app.config import settings


# ──────────────────────────────────────────────
#  Provider-Konfiguration
# ──────────────────────────────────────────────

PROVIDERS: dict[str, dict[str, str]] = {
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key_field": "openai_api_key",
        "model_field": "openai_model",
        "embedding_model_field": "openai_embedding_model",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_field": "openrouter_api_key",
        "model_field": "openrouter_model",
    },
    "together": {
        "base_url": "https://api.together.xyz/v1",
        "api_key_field": "together_api_key",
        "model_field": "together_model",
        "embedding_model_field": "together_embedding_model",
    },
    "lmstudio": {
        "base_url_field": "lmstudio_base_url",
        "api_key_field": "lmstudio_api_key",
        "model_field": "lmstudio_model",
        "embedding_model_field": "lmstudio_embedding_model",
    },
    "ollama": {
        "base_url_field": "ollama_base_url",
        "api_key_field": "ollama_api_key",
        "model_field": "ollama_model",
        "embedding_model_field": "ollama_embedding_model",
    },
}


def _get_provider_config(provider_name: str) -> dict[str, str]:
    """Liefert die Konfiguration für einen Provider."""
    cfg = PROVIDERS.get(provider_name)
    if cfg is None:
        valid = list(PROVIDERS.keys())
        raise ValueError(f"Unbekannter LLM-Provider '{provider_name}'. Gültig: {valid}")
    return cfg


def _resolve_field(field_name: str | None) -> str | None:
    """Löst einen Feldnamen gegen die Settings auf."""
    if field_name is None:
        return None
    return getattr(settings, field_name, None) or None


def _resolve_base_url(cfg: dict[str, str]) -> str:
    """Ermittelt die Base-URL (direkt oder via Feldname)."""
    if "base_url" in cfg:
        return cfg["base_url"]
    field = cfg.get("base_url_field")
    if field:
        return _resolve_field(field) or "http://localhost:11434/v1"
    return "https://api.openai.com/v1"


def _resolve_api_key(cfg: dict[str, str]) -> str:
    """Ermittelt den API-Key (mit Generic-Override)."""
    # Generic-Override hat höchste Priorität
    if settings.llm_api_key:
        return settings.llm_api_key
    field = cfg.get("api_key_field")
    if field:
        return _resolve_field(field) or ""
    return ""


def _resolve_model(cfg: dict[str, str]) -> str:
    """Ermittelt das Modell (mit Generic-Override)."""
    # Generic-Override hat höchste Priorität
    if settings.llm_model:
        return settings.llm_model
    field = cfg.get("model_field")
    if field:
        return _resolve_field(field) or "gpt-4-turbo"
    return "gpt-4-turbo"


def _resolve_embedding_model(cfg: dict[str, str]) -> str:
    """Ermittelt das Embedding-Modell (mit Generic-Override)."""
    # Generic-Override hat höchste Priorität
    if settings.embedding_model:
        return settings.embedding_model
    field = cfg.get("embedding_model_field")
    if field:
        return _resolve_field(field) or "text-embedding-nomic-embed-text-v1.5"
    return "text-embedding-nomic-embed-text-v1.5"


# ──────────────────────────────────────────────
#  Public API
# ──────────────────────────────────────────────


def build_chat_model() -> ChatOpenAI:
    """Erzeugt ein Chat-Modell für den konfigurierten Provider."""
    provider = settings.llm_provider
    cfg = _get_provider_config(provider)

    # Generic-Override für base_url
    if settings.llm_base_url:
        base_url = settings.llm_base_url
    else:
        base_url = _resolve_base_url(cfg)

    api_key = _resolve_api_key(cfg)
    model = _resolve_model(cfg)

    logger.info(f"  LLM: provider={provider} model={model} base_url={base_url}")

    return ChatOpenAI(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=settings.agent_temperature,
        max_tokens=settings.agent_max_tokens,
    )


def build_embeddings() -> Any:
    """
    Erzeugt ein Embedding-Modell für den konfigurierten Embedding-Provider.

    Fallback-Logik:
    1. Nutze ``embedding_provider`` (z. B. lmstudio, ollama, together).
    2. Falls der Chat-Provider OpenRouter ist (keine Embeddings) → lmstudio.
    3. Sonst: gleicher Provider wie Chat.
    """
    provider = settings.embedding_provider

    # Automatischer Fallback für OpenRouter
    if not provider or provider == "openrouter":
        if settings.llm_provider == "openrouter":
            provider = "lmstudio"
            logger.info(
                "  Embeddings: OpenRouter nicht unterstützt → Fallback auf lmstudio"
            )
        else:
            provider = settings.llm_provider

    cfg = _get_provider_config(provider)

    # Generic-Override für base_url
    if settings.llm_base_url:
        base_url = settings.llm_base_url
    else:
        base_url = _resolve_base_url(cfg)

    api_key = _resolve_api_key(cfg)
    model = _resolve_embedding_model(cfg)

    kwargs: dict[str, Any] = {
        "model": model,
        "openai_api_key": api_key,
        "openai_api_base": base_url,
    }

    # OpenAI und Together unterstützen dimensions-Parameter
    if provider in ("openai", "together"):
        kwargs["dimensions"] = settings.vector_dimension

    logger.info(
        f"  Embeddings: provider={provider} model={model} base_url={base_url}"
    )

    return OpenAIEmbeddings(**kwargs)