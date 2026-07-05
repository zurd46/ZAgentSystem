"""Provider-Factory für Chat- und Embedding-Modelle.

Kapselt die Auswahl des LLM-Providers. Alle unterstützten Provider
(OpenAI, OpenRouter, Together AI, LM Studio, Ollama) sprechen die
OpenAI-kompatible API, daher reicht `langchain-openai` mit einer je
Provider unterschiedlichen ``base_url`` und ``api_key`` aus.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from loguru import logger

from app.config import settings

# Globaler Semaphor: serialisiert LLM-Aufrufe. Lokale Backends (LM Studio/Ollama)
# bedienen i. d. R. nur EIN Modell gleichzeitig – parallele Requests führen zu
# „Model unloaded"/Timeout-Churn. Bei Cloud-Providern kann die Grenze höher sein.
_llm_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _llm_semaphore
    if _llm_semaphore is None:
        _llm_semaphore = asyncio.Semaphore(max(1, int(getattr(settings, "llm_max_concurrency", 1))))
    return _llm_semaphore


# Fehlertexte, die auf ein transientes Provider-Problem hindeuten (Retry sinnvoll).
_TRANSIENT_MARKERS = (
    "model unloaded", "model not found", "failed to load model", "loading",
    "connection", "timeout", "temporarily", "503", "502", "429", "overloaded",
)


class TokenBudgetExceeded(RuntimeError):
    """Das Token-Budget eines Workflows ist aufgebraucht."""


def _check_budget(workflow_id: str | None) -> None:
    """Bricht ab, wenn der Workflow sein hartes Token-Budget überschritten hat."""
    budget = int(getattr(settings, "token_budget_per_workflow", 0) or 0)
    if not workflow_id or budget <= 0:
        return
    from app.observability.usage import get_usage_tracker

    used = get_usage_tracker().workflow_tokens(workflow_id)
    if used >= budget:
        raise TokenBudgetExceeded(
            f"Token-Budget erschöpft: {used}/{budget} Tokens im Workflow {workflow_id[:8]} verbraucht."
        )


def _record_usage(response, llm: BaseChatModel, role: str | None, workflow_id: str | None) -> None:
    """Tokenverbrauch der Antwort erfassen (best-effort, nie fatal)."""
    try:
        from app.observability.usage import extract_usage, get_usage_tracker

        in_tok, out_tok = extract_usage(response)
        if in_tok or out_tok:
            model = getattr(llm, "model_name", None) or getattr(llm, "model", None) or "?"
            get_usage_tracker().record(
                model=str(model),
                role=role,
                input_tokens=in_tok,
                output_tokens=out_tok,
                workflow_id=workflow_id,
            )
    except Exception as exc:  # noqa: BLE001 - Metrik darf den Aufruf nie brechen
        logger.debug(f"Usage-Tracking übersprungen: {exc}")


async def robust_ainvoke(
    llm: BaseChatModel,
    messages: list[BaseMessage],
    *,
    retries: int | None = None,
    base_delay: float = 2.0,
    role: str | None = None,
    workflow_id: str | None = None,
):
    """LLM-Aufruf, serialisiert (Semaphor) + Retry mit Backoff bei transienten
    Fehlern (v. a. LM Studios „Model unloaded", das beim nächsten Request neu
    lädt). So laufen Agenten auch bei JIT-Modell-Verwaltung zuverlässig durch.

    Erfasst zusätzlich den Tokenverbrauch (``role``/``workflow_id`` für die
    Zuordnung) und erzwingt ein optionales hartes Token-Budget je Workflow.
    """
    _check_budget(workflow_id)
    attempts = retries if retries is not None else max(1, int(getattr(settings, "llm_retries", 4)))
    last_exc: Exception | None = None
    async with _get_semaphore():
        for attempt in range(1, attempts + 1):
            try:
                response = await llm.ainvoke(messages)
                _record_usage(response, llm, role, workflow_id)
                return response
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                msg = str(exc).lower()
                transient = any(m in msg for m in _TRANSIENT_MARKERS)
                if not transient or attempt == attempts:
                    raise
                delay = base_delay * attempt
                logger.warning(
                    f"LLM transient ({attempt}/{attempts}): {str(exc)[:80]} – warte {delay:.0f}s"
                )
                await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc

# Bekannte Provider-Namen
OPENAI = "openai"
OPENROUTER = "openrouter"
TOGETHER = "together"
LMSTUDIO = "lmstudio"
OLLAMA = "ollama"

SUPPORTED_PROVIDERS = (OPENAI, OPENROUTER, TOGETHER, LMSTUDIO, OLLAMA)


@dataclass(frozen=True)
class ProviderConfig:
    """Aufgelöste Verbindungsdaten für einen Provider."""

    name: str
    base_url: str | None
    api_key: str
    chat_model: str
    embedding_model: str
    #: OpenAI unterstützt das ``dimensions``-Feld bei Embeddings; andere nicht.
    supports_embedding_dimensions: bool


def _normalize(provider: str) -> str:
    return (provider or OPENAI).strip().lower()


def agent_override(role: str | None) -> dict:
    """Per-Agent-Override für eine Rolle (leeres Dict, wenn keiner gesetzt)."""
    if not role:
        return {}
    overrides = getattr(settings, "agent_overrides", None) or {}
    return overrides.get(str(role), {}) or {}


def resolve_agent_model(role: str | None = None) -> dict:
    """Effektives Modell einer Rolle (provider/model/temperature/base_url) – ohne
    das Modell zu instanziieren. Für Anzeige-Zwecke (Dashboard)."""
    ov = agent_override(role)
    cfg = resolve_provider(ov.get("provider"))
    return {
        "provider": cfg.name,
        "model": ov.get("model") or cfg.chat_model,
        "temperature": ov.get("temperature", settings.agent_temperature),
        "base_url": cfg.base_url,
    }


def resolve_provider(provider: str | None = None) -> ProviderConfig:
    """Löst Provider-Name -> konkrete Verbindungsdaten auf.

    Jeder Provider hat eigene ``base_url`` und ``api_key`` (bei LM Studio und
    Ollama sind das die lokalen Endpunkte + optionale Keys).

    Die generischen Overrides (``llm_model``, ``llm_base_url``, ``llm_api_key``)
    gelten NUR für den aktiven Chat-Provider (``settings.llm_provider``) –
    sie dürfen nicht in einen anderen, explizit angeforderten Provider
    (z. B. den Embedding-Provider) durchschlagen.
    """
    name = _normalize(provider or settings.llm_provider)
    is_active = provider is None or name == _normalize(settings.llm_provider)

    if name == OPENAI:
        cfg = ProviderConfig(
            name=name,
            base_url=None,  # LangChain nutzt den OpenAI-Standard-Endpunkt
            api_key=settings.openai_api_key,
            chat_model=settings.openai_model,
            embedding_model=settings.openai_embedding_model,
            supports_embedding_dimensions=True,
        )
    elif name == OPENROUTER:
        cfg = ProviderConfig(
            name=name,
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            chat_model=settings.openrouter_model,
            # OpenRouter hat keinen Embeddings-Endpunkt -> Fallback OpenAI-Modell.
            embedding_model=settings.openai_embedding_model,
            supports_embedding_dimensions=False,
        )
    elif name == TOGETHER:
        cfg = ProviderConfig(
            name=name,
            base_url="https://api.together.xyz/v1",
            api_key=settings.together_api_key,
            chat_model=settings.together_model,
            embedding_model=settings.together_embedding_model,
            supports_embedding_dimensions=False,
        )
    elif name == LMSTUDIO:
        cfg = ProviderConfig(
            name=name,
            base_url=settings.lmstudio_base_url,
            api_key=settings.lmstudio_api_key or "lm-studio",
            chat_model=settings.lmstudio_model,
            embedding_model=settings.lmstudio_embedding_model,
            supports_embedding_dimensions=False,
        )
    elif name == OLLAMA:
        cfg = ProviderConfig(
            name=name,
            base_url=settings.ollama_base_url,
            api_key=settings.ollama_api_key or "ollama",
            chat_model=settings.ollama_model,
            embedding_model=settings.ollama_embedding_model,
            supports_embedding_dimensions=False,
        )
    else:
        raise ValueError(
            f"Unbekannter LLM-Provider '{name}'. "
            f"Erlaubt: {', '.join(SUPPORTED_PROVIDERS)}"
        )

    if not is_active:
        # Explizit angeforderter Nicht-Chat-Provider: eigene URL/Key behalten.
        return cfg

    # Generische Overrides nur für den aktiven Chat-Provider anwenden.
    return ProviderConfig(
        name=cfg.name,
        base_url=settings.llm_base_url or cfg.base_url,
        api_key=settings.llm_api_key or cfg.api_key,
        chat_model=settings.llm_model or cfg.chat_model,
        embedding_model=cfg.embedding_model,
        supports_embedding_dimensions=cfg.supports_embedding_dimensions,
    )


def build_chat_model(
    provider: str | None = None,
    *,
    role: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> BaseChatModel:
    """Baut das Chat-Modell für einen Provider bzw. eine Agenten-Rolle.

    Auflösungs-Reihenfolge (spezifisch schlägt allgemein):
    1. explizite Funktionsargumente (``provider``/``temperature``/``max_tokens``)
    2. Per-Agent-Override für ``role`` (provider/model/temperature/max_tokens)
    3. globale Defaults des aktiven Providers
    """
    ov = agent_override(role)

    # Provider: Argument > Rollen-Override > aktiver Provider (None -> aktiv).
    chosen_provider = provider or ov.get("provider")
    cfg = resolve_provider(chosen_provider)

    model = ov.get("model") or cfg.chat_model
    temp = (
        temperature
        if temperature is not None
        else ov.get("temperature", settings.agent_temperature)
    )
    tokens = (
        max_tokens
        if max_tokens is not None
        else ov.get("max_tokens", settings.agent_max_tokens)
    )

    if not cfg.api_key:
        # Lokale Provider brauchen keinen echten Key; Cloud-Provider schon.
        if cfg.name in (OPENAI, OPENROUTER, TOGETHER):
            logger.warning(
                f"Kein API-Key für Provider '{cfg.name}' gesetzt – "
                f"Aufrufe werden vermutlich fehlschlagen."
            )

    logger.info(
        f"Initialisiere Chat-Modell: role={role or '-'} provider={cfg.name} "
        f"model={model} base_url={cfg.base_url or 'openai-default'}"
    )

    return ChatOpenAI(
        model=model,
        temperature=temp,
        max_tokens=tokens,
        api_key=cfg.api_key or "not-needed",
        base_url=cfg.base_url,
    )


def build_embeddings(provider: str | None = None) -> OpenAIEmbeddings:
    """Baut das Embedding-Modell für den Embedding-Provider.

    Nutzt ``embedding_provider`` falls gesetzt, sonst ``llm_provider``.
    """
    name = provider or settings.embedding_provider or settings.llm_provider

    if _normalize(name) == OPENROUTER:
        logger.warning(
            "OpenRouter bietet keinen Embeddings-Endpunkt – falle für Embeddings "
            "auf OpenAI zurück. Setze EMBEDDING_PROVIDER explizit für lokale Modelle."
        )
        name = OPENAI

    cfg = resolve_provider(name)
    model = settings.embedding_model or cfg.embedding_model

    kwargs: dict = {
        "model": model,
        "api_key": cfg.api_key or "not-needed",
        "base_url": cfg.base_url,
    }

    if cfg.supports_embedding_dimensions:
        # Nur OpenAI text-embedding-3-* unterstützt frei wählbare Dimensionen.
        kwargs["dimensions"] = settings.vector_dimension
    else:
        # Lokale / kompatible Endpunkte kennen tiktoken-Chunking oft nicht.
        kwargs["check_embedding_ctx_length"] = False

    logger.info(
        f"Initialisiere Embeddings: provider={cfg.name} model={model} "
        f"base_url={cfg.base_url or 'openai-default'}"
    )

    return OpenAIEmbeddings(**kwargs)
