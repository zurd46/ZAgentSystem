"""Tests für die LLM-Provider-Factory (Multi-Provider + Per-Agent-Modell)."""

from __future__ import annotations

import pytest

from app.config import settings
from app.llm import providers


class _CapturingChat:
    """Stub, der die übergebenen kwargs festhält (kein Netzwerk)."""

    last_kwargs: dict = {}

    def __init__(self, **kwargs):
        _CapturingChat.last_kwargs = kwargs


class _CapturingEmbeddings:
    last_kwargs: dict = {}

    def __init__(self, **kwargs):
        _CapturingEmbeddings.last_kwargs = kwargs


@pytest.fixture(autouse=True)
def _patch_langchain(monkeypatch):
    monkeypatch.setattr(providers, "ChatOpenAI", _CapturingChat)
    monkeypatch.setattr(providers, "OpenAIEmbeddings", _CapturingEmbeddings)
    # Saubere, bekannte Provider-Konfiguration für jeden Test.
    monkeypatch.setattr(settings, "llm_provider", "openrouter", raising=False)
    monkeypatch.setattr(settings, "llm_model", "", raising=False)
    monkeypatch.setattr(settings, "llm_base_url", "", raising=False)
    monkeypatch.setattr(settings, "llm_api_key", "", raising=False)
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or", raising=False)
    monkeypatch.setattr(settings, "openrouter_model", "openai/gpt-4o-mini", raising=False)
    monkeypatch.setattr(settings, "lmstudio_base_url", "http://localhost:1234/v1", raising=False)
    monkeypatch.setattr(settings, "lmstudio_api_key", "lm-studio", raising=False)
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434/v1", raising=False)
    monkeypatch.setattr(settings, "ollama_api_key", "ollama", raising=False)
    monkeypatch.setattr(settings, "ollama_model", "llama3.1", raising=False)
    monkeypatch.setattr(settings, "agent_temperature", 0.2, raising=False)
    monkeypatch.setattr(settings, "agent_max_tokens", 4096, raising=False)
    monkeypatch.setattr(settings, "agent_overrides", {}, raising=False)


# ── resolve_provider ──────────────────────────────────────────


@pytest.mark.parametrize(
    "name,expected_base",
    [
        ("openai", None),
        ("openrouter", "https://openrouter.ai/api/v1"),
        ("together", "https://api.together.xyz/v1"),
        ("lmstudio", "http://localhost:1234/v1"),
        ("ollama", "http://localhost:11434/v1"),
    ],
)
def test_resolve_all_providers(name, expected_base):
    cfg = providers.resolve_provider(name)
    assert cfg.name == name
    assert cfg.base_url == expected_base


def test_unknown_provider_raises():
    with pytest.raises(ValueError):
        providers.resolve_provider("does-not-exist")


def test_generic_override_only_affects_active_provider(monkeypatch):
    # Aktiver Chat-Provider ist openrouter; globaler Override soll nur dort greifen.
    monkeypatch.setattr(settings, "llm_base_url", "https://proxy/v1", raising=False)
    monkeypatch.setattr(settings, "llm_api_key", "override", raising=False)

    active = providers.resolve_provider(None)  # openrouter (aktiv)
    assert active.base_url == "https://proxy/v1"
    assert active.api_key == "override"

    # LM Studio explizit angefragt -> darf NICHT vom globalen Override überschrieben werden.
    lms = providers.resolve_provider("lmstudio")
    assert lms.base_url == "http://localhost:1234/v1"
    assert lms.api_key == "lm-studio"


# ── build_chat_model + Per-Agent-Overrides ────────────────────


def test_build_chat_model_uses_active_provider():
    providers.build_chat_model()
    kw = _CapturingChat.last_kwargs
    assert kw["base_url"] == "https://openrouter.ai/api/v1"
    assert kw["model"] == "openai/gpt-4o-mini"
    assert kw["temperature"] == 0.2


def test_per_agent_override_provider_and_model(monkeypatch):
    monkeypatch.setattr(
        settings,
        "agent_overrides",
        {"backend": {"provider": "ollama", "model": "qwen2.5-coder", "temperature": 0.1}},
        raising=False,
    )
    providers.build_chat_model(role="backend")
    kw = _CapturingChat.last_kwargs
    assert kw["base_url"] == "http://localhost:11434/v1"  # ollama
    assert kw["model"] == "qwen2.5-coder"
    assert kw["temperature"] == 0.1


def test_per_agent_override_model_only_keeps_active_provider(monkeypatch):
    monkeypatch.setattr(
        settings, "agent_overrides", {"architect": {"model": "big-model"}}, raising=False
    )
    providers.build_chat_model(role="architect")
    kw = _CapturingChat.last_kwargs
    assert kw["base_url"] == "https://openrouter.ai/api/v1"  # bleibt aktiver Provider
    assert kw["model"] == "big-model"


def test_role_without_override_falls_back_to_defaults():
    providers.build_chat_model(role="frontend")
    kw = _CapturingChat.last_kwargs
    assert kw["model"] == "openai/gpt-4o-mini"
    assert kw["temperature"] == 0.2


# ── build_embeddings ──────────────────────────────────────────


def test_embeddings_openrouter_falls_back_to_openai(monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "openrouter", raising=False)
    monkeypatch.setattr(settings, "openai_embedding_model", "text-embedding-3-small", raising=False)
    monkeypatch.setattr(settings, "vector_dimension", 1536, raising=False)
    providers.build_embeddings()
    kw = _CapturingEmbeddings.last_kwargs
    assert kw["base_url"] is None  # OpenAI-Default
    assert "dimensions" in kw  # OpenAI unterstützt dimensions


def test_embeddings_local_provider_no_dimensions(monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "lmstudio", raising=False)
    monkeypatch.setattr(
        settings, "lmstudio_embedding_model", "nomic-embed", raising=False
    )
    providers.build_embeddings()
    kw = _CapturingEmbeddings.last_kwargs
    assert kw["base_url"] == "http://localhost:1234/v1"
    assert "dimensions" not in kw
    assert kw["check_embedding_ctx_length"] is False
